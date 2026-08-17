# AI-HQ Multi-Model Orchestrator Report

Verified **2026-08-09**. This report separates `MEASURED`, `ESTIMATED`, and
`UNAVAILABLE`. It does not claim a premium-token saving without paired model
runs.

## Executive Verdict

**Orchestrator: PARTIAL / PHASE 2 LIVE BENCHMARKED / SHADOW ROUTING.**

The optional router is useful as a recommendation layer and preserves the
existing Cursor/Codex workflow. Live catalog discovery works for OpenCode Zen,
OpenRouter, and NVIDIA's public model catalog. Provider authentication and
account quota are not uniformly verified. Automatic paid spillover is disabled.
The Phase 2 addendum below supersedes this Phase 1 candidate-only assessment.
Premium usage improvement remains **UNAVAILABLE** because no paired premium
baseline was run.


## Phase 2 Live Update — supersedes Phase 1 candidate-only claims

### Executive Verdict

**Orchestrator: PARTIAL / LIVE BENCHMARKED / SHADOW ROUTING.**

Phase 2 produced real free-client generation evidence through the existing
OpenCode CLI. It did not produce a zero-spend proof, a premium baseline, or a
scout-plus-premium-integrator comparison. Therefore free routes are **shadow
only**. The normal daily workflow remains unchanged. Automatic paid spillover
remains disabled.

The empirical result is useful but narrow: one configured free client was
callable, eight live Zen free IDs were tested, and 28 bounded fixture calls were
made (26 primary calls plus two football-data supplemental calls). The rubric cleared a free scout, research, data, and narrow TypeScript
candidate. It did not clear normal implementation, review, Godot, UI,
simulation,
or large-context routing.

### Provider Authentication and Safety Table

| PROVIDER | AUTH | FREE STATUS | HEALTH | BILLING SAFETY | PRIVACY | AUTO-ROUTE? | MANUAL ACTION |
|---|---|---|---|---|---|---|---|
| NVIDIA Build / NIM | CLIENT_STORE_PRESENT_GENERATION_UNTESTED | DEVELOPER_ACCESS_OR_HOSTED_TRIAL_UNVERIFIED | CATALOG_REACHABLE | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Verify key-backed generation and zero-spend guard. |
| OpenCode / Zen | AUTHENTICATED_CLIENT_STORE_AND_GENERATION_OBSERVED | FREE_MODELS_OBSERVED | DEGRADED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | No action; keep free routes shadow until hard billing guard is verified. |
| Cline | LOCAL_CONFIG_PRESENT_PROVIDER_UNKNOWN | FREE_TAGGED_MODELS_DOCUMENTED | CLIENT_INSTALLED | MANUAL_ONLY | NO_SENSITIVE_DATA | NO | No action; preserve current safe state. |
| Google Gemini API | UNKNOWN | FREE_TIER_ACCOUNT_DEPENDENT | AUTH_REQUIRED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Manual API key/project; do not link billing. |
| Mistral API | AUTHENTICATED_NATIVE_CLIENT_STORE_AND_GENERATION_OBSERVED | FREE_NOT_VERIFIED_NONZERO_COST_OBSERVED | HEALTHY | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Native probes reported non-zero cost; no automatic free route. |
| Cerebras Inference | CONFIGURED_VIA_OMNIROUTE_UNVERIFIED | $5_NEW_ACCOUNT_CREDIT_AND_FREE_TIER_DOCUMENTED | AUTH_REQUIRED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Manual API key/project; do not link billing. |
| Groq | CONFIGURED_VIA_OMNIROUTE_UNVERIFIED | FREE_PLAN_DOCUMENTED | AUTH_REQUIRED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Manual API key/project; do not link billing. |
| OpenRouter | CONFIGURED_VIA_OMNIROUTE_UNVERIFIED | FREE_VARIANTS_AND_OPENROUTER_FREE_OBSERVED | CATALOG_REACHABLE | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | Verify key-backed generation and zero-spend guard. |
| TokenRouter | AUTHENTICATED_CATALOG_AND_STREAM_PROBE_ENV_BRIDGE_REQUIRED | KIMI_K3_FREE_LABEL_LIVE_PRICE_UNVERIFIED | DEGRADED | MANUAL_ONLY | NO_SENSITIVE_DATA | NO | Launch OpenCode with the configured TOKENROUTER_API_KEY environment reference; do not auto-route until full-fixture reliability and billing are proven. |
| Kimi / Moonshot direct | UNKNOWN | MEMBERSHIP_AND_API_SEPARATE | UNVERIFIED | MANUAL_ONLY | NO_SENSITIVE_DATA | NO | Identify exact service/domain before auth. |
| GitHub Models | GH_CLI_AUTH_PRESENT_CATALOG_UNVERIFIED | INCLUDED_FREE_RATE_LIMITED_USAGE | MODEL_CATALOG_REMOVED | MANUAL_ONLY | PUBLIC_CODE_OK | NO | Wait for/verify official catalog after HTTP 410 brownout. |
| Hugging Face Inference Providers | UNKNOWN | $0.10_MONTHLY_FREE_USER_CREDIT | UNVERIFIED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | No action; preserve current safe state. |
| Cloudflare Workers AI | UNKNOWN | 10,000_NEURONS_PER_DAY | UNVERIFIED | BILLING_UNKNOWN | NO_SENSITIVE_DATA | NO | No action; preserve current safe state. |
| Local Ollama | LOCAL_RUNTIME_PRESENT | LOCAL_ONLY | CATALOG_REACHABLE | SAFE_FREE | LOCAL_ONLY | NO | Do not download a large model. |
| Codex / ChatGPT-backed subscription | LOCAL_AUTH_STORE_PRESENT | SUBSCRIPTION_INCLUDED | CLIENT_INSTALLED | SAFE_INCLUDED | PRIVATE_CODE_OK | YES | No action; preserve current safe state. |
| Cursor subscription | INSTALLED_UNVERIFIED | SUBSCRIPTION_INCLUDED | CLIENT_INSTALLED | SAFE_INCLUDED | PRIVATE_CODE_OK | YES | No action; preserve current safe state. |


### Live Model Candidates and Role Winners

The shortlist contains 24 candidates: eight OpenCode Zen free IDs that were
callable through the existing client, plus 16 OpenRouter catalog-only free IDs.
Only OpenCode IDs were generation-tested. Quality threshold: **75/100** from a
transparent automated fixture rubric. A score is not a production acceptance
test.

| ROLE | PRIMARY MODEL | PROVIDER | FREE? | FALLBACK | WHY |
|---|---|---|---|---|---|
| FAST | `mimo-v2.5-free` | opencode | YES | Cursor Auto /scout | Measured rubric score 100.0; latency 14408.2 ms; provider remains shadow-only. |
| SCOUT | `mimo-v2.5-free` | opencode | YES | Cursor Auto /scout | Measured rubric score 100.0; latency 14408.2 ms; provider remains shadow-only. |
| RESEARCH | `deepseek-v4-flash-free` | opencode | YES | Cursor Auto /build | Measured rubric score 100.0; latency 15921.7 ms; provider remains shadow-only. |
| REVIEW | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | Cursor Auto /build | No candidate met the threshold with a completed paired response. |
| LARGE_CONTEXT | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | Cursor Auto /build | No candidate met the threshold with a completed paired response. |
| NARROW_BUILD | `mimo-v2.5-free` | opencode | YES | Cursor Auto /build | Measured rubric score 80.0; latency 19001.1 ms; provider remains shadow-only. |
| NORMAL_BUILD | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | GPT-5.6 Sol Medium / Codex | No candidate met the threshold with a completed paired response. |
| GODOT | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | GPT-5.6 Sol Medium / Codex | No candidate met the threshold with a completed paired response. |
| TYPESCRIPT | `mimo-v2.5-free` | opencode | YES | Cursor Auto /build | Measured rubric score 80.0; latency 19001.1 ms; provider remains shadow-only. |
| UI | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | Cursor Auto /build | No candidate met the threshold with a completed paired response. |
| DATA | `deepseek-v4-flash-free` | opencode | YES | Cursor Auto /build | Supplemental football-data trial scored 100.0; latency 15312.0 ms; provider remains shadow-only. |
| SIMULATION | `NO_QUALIFIED_FREE_MODEL` | opencode | NO | GPT-5.6 Sol Medium / Codex | No candidate met the threshold with a completed paired response. |


### Benchmark Method and Measured Result

* Budget: 26 maximum primary free model calls plus two bounded football-data supplemental calls; **0 premium calls allowed**.
* Fixtures: isolated snapshots for repository scouting, narrow TypeScript,
  24-file multi-file work, Godot/GDScript, research/provenance, football data,
  simulation, diff review, and UI quality. No live project was edited.
* Candidates: eight live OpenCode free IDs were tested. The 16 OpenRouter IDs
  in the shortlist were catalog-only because no direct generation key was
  available.
* Scoring: paired prompts, structured JSON request, read-only tool calls allowed,
  no write tools, automated role rubric, threshold 75. Human judging was not
  performed.

| METRIC | RESULT | STATUS |
|---|---:|---|
| Free calls | 28 | MEASURED |
| Premium calls | 0 | MEASURED |
| Free tokens | 246421 | MEASURED where client returned usage |
| Premium tokens | 0 | MEASURED for this benchmark; not a task-saving claim |
| Successful fixture calls | 10/28 (35.7%) | MEASURED |
| Aggregate elapsed | 568.0 s | MEASURED |
| Premium-only baseline | UNAVAILABLE | Protected premium quota |
| Scout + premium integrator | UNAVAILABLE | Protected premium quota |
| Human intervention | UNAVAILABLE | Text proposals only |



### Routing Policy After Phase 2

* TINY: Cursor Tab / Inline. No orchestration.
* SCOUT: measured MiMo V2.5 Free recommendation, then Cursor Auto /scout.
  **Shadow only** while the OpenCode billing guard is unknown and while the
  circuit breaker is open after benchmark timeouts.
* RESEARCH: measured DeepSeek V4 Flash Free recommendation, with provenance
  skill and Cursor/Codex fallback. **Shadow only**.
* REVIEW: no free model qualified. Use Cursor Auto review or Codex when risk is
  material.
* NARROW_BUILD / TypeScript: MiMo V2.5 Free passed the fixture rubric at 80/100.
  Keep **shadow only** until a real low-risk task confirms the result.
* NORMAL_BUILD: Cursor Auto /build immediately. No free normal-build winner.
* HARD and DEEP: GPT-5.6 Sol Medium through Codex remains protected.
* LONG: Codex with compact evidence packet when appropriate.

The router now requires `evidenceStatus=MEASURED` for free model selection. It
never assigns a catalog-only OpenRouter candidate as an evidence-backed winner.
The OpenCode provider circuit breaker opened after 15/26 primary non-completed calls and
records a bounded degraded window. It performs no identical automatic retry.

### Free Scout → Premium Integrator Experiment

**UNAVAILABLE.** No premium generation call was made. The 28-call free-only
benchmark measured scout output and fixture proposals, not premium context
savings. Premium tokens/task before and after therefore remain `UNAVAILABLE`.

### Free Reviewer Experiment

**Rejected for automatic routing.** Both paired review attempts failed to
complete under the benchmark timeout. A catalog-only free reviewer is not a
winner.

### Free Coder Experiment

**Shadow only for narrow TypeScript.** MiMo V2.5 Free completed the narrow
fixture at 80/100. It did not qualify normal multi-file implementation, and no
free coding route is enabled automatically.

### Premium Usage Before vs After

| METRIC | BEFORE | AFTER | STATUS |
|---|---|---|---|
| Premium tokens/task | UNAVAILABLE | UNAVAILABLE | No paired production task |
| Premium model calls/task | UNAVAILABLE | 0 in this benchmark | MEASURED benchmark policy, not savings |
| Total tokens/task | UNAVAILABLE | UNAVAILABLE | No paired production task |
| Task success | UNAVAILABLE | 30.8% fixture-call success | Not comparable to baseline |
| Quality | UNAVAILABLE | Role rubric; winners listed above | Not human-adjudicated |
| Elapsed time | UNAVAILABLE | 568.0 s aggregate / 20.3 s per call average | MEASURED benchmark |

The mesh has **not** earned a numerical premium-usage reduction claim. The
safe result is a measured free delegation capability plus protected premium
fallbacks.

### Security, Privacy, and Spend Gate

* No key value was printed, stored, or copied. No browser cookies or passwords
  were read. No account, card, credit, subscription, or renewal was changed.
* OpenCode Zen is classified `BILLING_UNKNOWN` and `NO_SENSITIVE_DATA`. Do not
  send secrets, private personal files, or unrelated private code to it.
* `automaticPaidSpillover=false` remains frozen. Free external providers are
  not automatic unless `billingSafety` is `SAFE_FREE` or `SAFE_INCLUDED`.
* Shadow routes hash the task instead of retaining task text in
  `benchmarks/shadow-routes.jsonl`.

### Frozen Phase 2 Configuration

* Automatic paid spillover: **DISABLED**.
* Free scout route: **SHADOW ONLY**.
* Free research route: **SHADOW ONLY**.
* Free reviewer route: **REJECTED / Cursor fallback**.
* Free coding route: **SHADOW ONLY for narrow TypeScript; rejected for normal build**.
* Premium integrator: existing Cursor Auto / Codex GPT-5.6 Sol Medium.
* Deep: GPT-5.6 Sol Medium remains protected.
* Evidence packet schema: `benchmarks/evidence-packet.schema.json`.
* Live run details: `benchmarks/runs/` and `benchmarks/MULTI-MODEL-BENCHMARK.json`.


## Existing AI Stack

- Tiny: Cursor Tab / Inline.
- Unknown: `/scout` + Auto.
- Normal: `/build` + Auto.
- Hard: `/deep` + GPT-5.6 Sol Medium.
- Long/system: Codex CLI.
- OpenCode, Cline CLI, OmniRoute, Ollama, GitHub CLI, and Codex are installed or
  present in local configuration. The current Cline config points to a local
  OpenAI-compatible endpoint; Cline account state was not exposed.
- Existing `.ai-stack` scripts already provide OpenCode scout/reviewer/builder
  roles. The new router does not replace those scripts.

## Live Providers Discovered

| PROVIDER | AUTH | FREE STATUS | BEST MODEL(S) | LIMIT | HEALTH | AUTO-ROUTE? | MANUAL ACTION |
|---|---|---|---|---|---|---|---|
| NVIDIA Build/NIM | UNKNOWN | hosted/developer free access not verified | live catalog includes Nemotron, DeepSeek, GLM, Kimi | catalog is not proof of free inference | CATALOG_REACHABLE | NO | Verify Build key and current quota |
| OpenCode/Zen | UNKNOWN | live free IDs observed | DeepSeek V4 Flash Free, North Mini Code Free, MiMo V2.5 Free | Zen account/billing path unclear | CATALOG_REACHABLE | NO | Verify account and no-charge behavior |
| Cline | local config present; account unknown | FREE-tagged catalog documented | model-dependent | provider catalog is account-scoped | CLIENT_INSTALLED | NO | Verify Cline provider without adding credits |
| Google Gemini | UNKNOWN | free tier | current Flash family, model-dependent | exact RPM/TPM/RPD in AI Studio | AUTH_UNVERIFIED | NO | Create/verify unbilled AI Studio key |
| Mistral | Native OpenCode auth store and generation observed | Free status not verified; non-zero cost observed | Codestral latest, Mistral Small latest | account billing/limits unknown | HEALTHY | NO | Do not use as a free route; verify billing state manually |
| Cerebras | OmniRoute provider label; key unverified | $5 new-account credit + free tier | GPT OSS 120B | free tier is rate/context limited | AUTH_REQUIRED | NO | Verify free account and hard stop |
| Groq | OmniRoute provider label; key unverified | Free plan | Llama 3.3 70B | 30 RPM / 1K RPD example | AUTH_REQUIRED | NO | Verify Free plan Limits page |
| OpenRouter | OmniRoute config present; direct key unverified | live free variants and router | `openrouter/free`, Nemotron, North Mini Code | 50 free requests/day unless credits purchased | CATALOG_REACHABLE | NO | Verify key; never buy credits |
| TokenRouter | Authenticated catalog and stream probe; env bridge required | Kimi K3 Free label live; price/quota unverified | Kimi K3 Free | full-fixture OpenCode timeout | DEGRADED | NO | Keep manual-only until full-fixture reliability and billing are proven |
| Kimi direct | UNKNOWN | membership/API separate | NONE ASSIGNED | API pricing/terms separate | UNVERIFIED | NO | Verify official Moonshot path |
| GitHub Models | GitHub CLI auth present | included free quota | current catalog-dependent | paid use is opt-in; account quota varies | AUTH_PRESENT_CATALOG_UNVERIFIED | NO | Verify Models endpoint and paid-off state |
| Hugging Face | UNKNOWN | $0.10/month Free-user credit | provider-dependent | too small for core coding | UNVERIFIED | NO | Verify token and remaining credit |
| Cloudflare Workers AI | UNKNOWN | 10,000 neurons/day | Qwen Coder / Kimi candidates | Paid plan can charge overage | UNVERIFIED | NO | Verify Free plan and hard stop |
| Ollama | local runtime installed | local-only | none observed | model listing timed out | NO_MODEL_OBSERVED | NO | Do not download a large model for this task |
| Codex | local auth store present | subscription included | GPT-5.6 Sol Medium | account allowance | CLIENT_INSTALLED | YES (existing route) | none |
| Cursor | installed | subscription included | Auto | account allowance | CLIENT_INSTALLED | YES (existing route) | none |

## Provider Authentication State

Only presence signals were inspected. No key values were printed, copied, or
stored. Environment variable names, tool-native store presence, and client
installation were used as evidence. The registry intentionally records
`UNKNOWN` when account or billing state cannot be verified without a provider
dashboard or explicit key-backed request.

## Free Capacity

- OpenCode Zen catalog: **61** live model records; free IDs included DeepSeek
  V4 Flash Free, MiMo V2.5 Free, Ling variants, Nemotron 3 Ultra Free, North
  Mini Code Free, Laguna S 2.1 Free, and LongCat 2.0 Free.
- OpenRouter catalog: **400** live model records at refresh; free IDs and
  `openrouter/free` were observed. The free FAQ documents 50 free-model API
  requests/day unless at least $10 credits have been purchased; no credits were
  purchased.
- NVIDIA catalog: **100** live model records at refresh. The endpoint exposed
  catalog metadata without proving that hosted inference is free.
- Cerebras, Groq, and Gemini remain auth-required or account-dependent. Native
  Mistral OpenCode probes succeeded but reported non-zero costs, so they are
  not counted as free capacity. TokenRouter exposed an authenticated catalog
  and a short stream, but full-fixture OpenCode reliability remains unproven.

## Expiring Credits / Offers

See `FREE-AI-OFFERS.md`. No expiry was guessed. Cerebras $5 credits and the
Hugging Face $0.10 monthly credit are treated as bonus capacity. Cloudflare's
10,000 neurons/day and GitHub's included quota are active allocations. No
trial with auto-renewal was activated.

## Models Evaluated

The candidate-only table in this Phase 1 section is retained for history. The
Phase 2 live winner table above is authoritative for current routing.

The suite evaluated live catalog availability and documented capabilities. It
did not rank model quality without paired calls. Role-specific quality fields
therefore remain `UNKNOWN` or `UNAVAILABLE` in `models/model-scores.json`.

### Required route table

| ROLE | PRIMARY MODEL | PROVIDER | FREE? | FALLBACK | WHY |
|---|---|---|---|---|---|
| FAST | `openrouter/free` | OpenRouter | YES | Cursor Auto | Live free router with tool/structured-output metadata; quality untested |
| SCOUT | `deepseek-v4-flash-free` | OpenCode | YES | Cursor Auto /scout | Live free catalog candidate; no paired quality winner |
| RESEARCH | `openrouter/free` | OpenRouter | YES | Codex research | Dynamic free catalog; provenance still requires a strong verifier |
| NORMAL BUILD | Cursor Auto /build | Cursor | NO, included | Codex GPT-5.6 Sol Medium | Existing proven workflow; do not force free coding |
| HARD BUILD | Cursor Auto /build | Cursor | NO, included | Codex GPT-5.6 Sol Medium | Existing daily route; free implementation evidence unavailable |
| DEEP | GPT-5.6 Sol Medium | Codex | NO, included | Cursor Auto | Existing high-risk escalation |
| REVIEW | `openrouter/free` | OpenRouter | YES | Cursor Auto review | Free independent review is plausible; quality untested |
| LARGE CONTEXT | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter | YES | Codex GPT-5.6 Sol Medium | Live catalog reports 1M context; no quality benchmark |
| GODOT | UNKNOWN | UNKNOWN | UNKNOWN | Codex / existing Godot skills | No paired Godot run |
| TYPESCRIPT | UNKNOWN | UNKNOWN | UNKNOWN | Cursor Auto /build | No paired TypeScript run |
| UI | UNKNOWN | UNKNOWN | UNKNOWN | Cursor Auto /build | No paired UI run |
| DATA | UNKNOWN | UNKNOWN | UNKNOWN | Codex research | No paired data-integrity run |
| SIMULATION | GPT-5.6 Sol Medium | Codex | NO, included | Cursor Auto | High-risk reasoning should escalate; free quality unverified |

Rows marked UNKNOWN are deliberate. A live catalog is evidence of availability,
not proof of coding quality.

## Providers Rejected for Automatic Routing

- TokenRouter: Kimi K3 Free is catalog/live-connectivity verified, but the
  custom OpenCode provider needs its configured environment bridge and timed
  out on the same full fixture. It remains manual-only.
- Mistral: authenticated native probes reported non-zero costs; free status is
  not verified, so no automatic free route is allowed.
- OpenCode Zen, OpenRouter, Cline, Mistral, Cerebras, Groq, Gemini, Cloudflare,
  and Hugging Face: all can expose paid paths or account-dependent usage, so
  they remain recommendation-only until a hard spend guard is proven.
- NVIDIA Build/NIM: catalog is reachable, but hosted quota and billing state
  are not verified.
- Ollama: no model was observed and the listing timed out; no download was
  justified.

## Security / Privacy Review

- No secret value is present in the registry, reports, benchmark outputs, or
  skills.
- The refresh command sends only catalog GET requests. It uses an environment
  key only when already present and never echoes it.
- Browser cookies, password stores, and unrelated personal files were not
  scraped.
- A project privacy class is an explicit future extension point; the default
  execution policy is recommendation-only for unverified external providers.
- Automatic paid spillover is disabled. No account, credit, subscription, or
  billing setting was changed.

## Orchestrator Architecture

`orchestrator/ai_router.py` is a stdlib-only Windows-compatible CLI. It contains
task classification, explainable weighted route scoring, skill selection,
health display, quota display, one-shot catalog refresh, dry-run handoff, and
fixture validation. It does not implement a code-edit engine, patch system,
terminal-agent framework, resident service, Docker layer, or model roulette.

The registry is `providers/provider-registry.json`. Scores are in
`models/model-scores.json`. Quota data is advisory unless a provider exposes a
source. Circuit-breaker fields are recorded for future health refreshes.

## Routing Rules

1. Known tiny/narrow work returns `DIRECT` and preserves Cursor Tab/Inline.
2. Reconnaissance, summaries, and reviews may recommend free capacity.
3. Normal implementation stays on Cursor Auto unless the user explicitly asks
   for a free route and a hard-free provider is verified.
4. Hard, subtle, simulation, and architecture work escalates immediately to
   the existing Codex/Cursor premium-included route.
5. A free quality failure is not retried identically. Change provider or
   escalate.
6. A provider with unknown billing, auth, quota, or endpoint identity cannot be
   automatic.

## Quota Strategy

The local ledger records `UNKNOWN` when authoritative provider data is absent.
Provider headers, dashboards, and account APIs are the source of truth. The
router does not reserve all free quota or rotate providers merely to consume
it. `ai quota` exposes the current advisory view.

## Premium Escalation

Premium means the existing Cursor/Codex subscription or included account
allowance. The router does not purchase credits or enable PAYG. `DEEP` and
`LONG` use the proven existing route because a cheap failed trajectory can cost
more time and context than one successful strong call.

## Skills Added

Existing local skill counts were inspected: approximately 19 Codex skills, 8
Cline skills, and 71 `.agents` skills. The canonical AI-HQ source adds 18 small,
lazy definitions or adapters for routing, provider health, quota, debugging,
review, tests, context, simulation, football provenance, UI, Godot, TypeScript,
data integrity, security, release gates, requirements, writing, and benchmark
analysis. Existing repo-scout and research-provenance content is reused rather
than expanded. No home directory was mutated.

## Shared Skill Architecture

`skills/index.json` is the adapter map. OpenCode supports `.agents/skills` and
loads `SKILL.md` on demand; the same canonical files can be exposed to Cline or
Codex through a reviewed path configuration or copy/junction. Cursor is kept
interactive and receives only route/skill metadata. There is no 1,825-file
prompt dump: the system adds capability lazily and only when a task matches.

## Benchmark Method

Fixtures represent scouting, narrow TypeScript, multi-file implementation,
Godot, current research, diff review, simulation debugging, and UI review.
They are isolated JSON snapshots under `benchmarks/fixtures/`. The command
validates fixtures and records the route decision. It does not invoke an
external provider by default. A real paired run must use identical fixtures for
baseline A and orchestrated B, capture tokens/calls/files/latency/retries/
success/quality/validation/diff/slop, and record authoritative usage.

## Benchmark Results

This Phase 1 paragraph is retained for historical context. Phase 2 measured
free-client calls and is reported in the live update above.

**MEASURED:** live catalog refresh for OpenCode (61), OpenRouter (400), and
NVIDIA (100); fixture validation; local route-classification overhead.

**UNAVAILABLE:** premium tokens per successful task, free tokens, premium/free
model calls, task success, quality, validation quality, diff size, slop, paired
latency, and ablation quality. No paired generation suite was authorized or
possible from the currently unverified direct credentials.

The machine-readable result is `benchmarks/MULTI-MODEL-BENCHMARK.json` and the
flat export is `benchmarks/MULTI-MODEL-BENCHMARK.csv`.

## Premium Usage Before vs After

| Metric | Before | After | Status |
|---|---|---|---|
| Premium tokens/task | UNAVAILABLE | UNAVAILABLE | No paired run |
| Premium model calls/task | UNAVAILABLE | UNAVAILABLE | No paired run |
| Total tokens/task | UNAVAILABLE | UNAVAILABLE | No paired run |
| Task success | UNAVAILABLE | UNAVAILABLE | Existing workflow not re-run |
| Quality | UNAVAILABLE | UNAVAILABLE | Existing workflow not re-run |
| Elapsed time | UNAVAILABLE | Router dry-run overhead MEASURED | No paired model run |

No token saving is claimed. The only guaranteed change is that free discovery
can be recommended without forcing every normal task through an orchestration
framework.

## Failure Rates

Provider generation failure rates are `UNAVAILABLE`. Catalog auth failures and
reachability are recorded in the registry. The router uses one bounded fallback
for plausible provider failure and no identical retry for a quality failure.

## Best Free Models by Role

This Phase 1 candidate list is superseded by the measured/qualified table in the
Phase 2 live update above.

No empirical winner is declared. Catalog candidates are:

- Scout: OpenCode `deepseek-v4-flash-free` or OpenRouter `openrouter/free`.
- Fast review: Cerebras `gpt-oss-120b` if the free account is verified.
- Research: OpenRouter `openrouter/free` or a verified Gemini free-tier Flash
  model.
- Large context: OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` based on
  live catalog metadata.
- Coder: **none assigned** until the TypeScript/multi-file fixture is paired.

## Best Overall Routes

Phase 2 shadow and rejection states above supersede this candidate-only route
description.

`FAST_FREE`, `SCOUT_FREE`, `RESEARCH_FREE`, `BUILD_BALANCED`, `DEEP`,
`REVIEW_FREE`, and `LONG` are the curated routes. They resolve dynamic catalogs
where possible and degrade to the preserved Cursor/Codex workflow. `BUILD_FREE`
is shadow-only for narrow TypeScript after MiMo passed one fixture; normal
multi-file free coding remains unqualified.

## Manual Authentication Opportunities

See `MANUAL-AUTH-QUEUE.md`. The highest-value low-complexity opportunities are
GitHub Models, Gemini free tier, Groq Free, Cerebras Free, and Mistral Free.
Only one should be enabled at a time, with paid use disabled.

## Frozen Configuration

- `automaticPaidSpillover: false`.
- `allowedBillingModes: HARD_FREE, SUBSCRIPTION_INCLUDED`.
- `automaticRetries: 1`.
- No automatic account creation, credit purchase, trial activation, or renewal.
- No direct third-party provider was forced into Codex or Cursor.
- Dynamic catalog refresh is manual and one-shot.
- Quality scores are directional automated fixture evidence, not production
  acceptance; no premium baseline was run.

## Sources

Phase 2 live verification also used [GitHub Models catalog](https://docs.github.com/en/rest/models/catalog) and [GitHub Models inference](https://docs.github.com/en/rest/models/inference).


Primary sources used include [OpenCode Zen](https://opencode.ai/docs/zen),
[OpenCode skills](https://opencode.ai/docs/skills/), [Cline provider docs](https://docs.cline.bot/getting-started/cline-provider),
[Cline orchestration](https://docs.cline.bot/cli/samples/model-orchestration),
[Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits),
[Mistral limits](https://help.mistral.ai/en/articles/698531-why-am-i-hitting-api-rate-limits-and-how-do-i-increase-them),
[Cerebras limits](https://inference-docs.cerebras.ai/support/rate-limits),
[Groq limits](https://console.groq.com/docs/rate-limits),
[OpenRouter free variants](https://openrouter.ai/docs/guides/routing/model-variants/free),
[GitHub Models billing](https://docs.github.com/en/billing/concepts/product-billing/github-models),
[Hugging Face pricing](https://huggingface.co/docs/inference-providers/en/pricing),
[Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/),
[NVIDIA NIM API](https://docs.nvidia.com/nim/large-language-models/latest/api-reference.html),
and [Moonshot Kimi Code](https://github.com/moonshotai/kimi-code).
The shared-skill design also follows the [Agent Skills specification](https://agentskills.io/specification) and the current [OpenAI skills guidance](https://github.com/openai/skills), while treating the deprecated catalog repository as reference only.

## Phase 2 Live Activation Addendum — Kimi K3 Free (historical pre-diagnostic; superseded by the final pass below)

### Kimi K3 Free

At the time of this historical entry, the exact model ID `moonshotai/kimi-k3-free` was present in the authenticated
TokenRouter `/v1/models` response. The later bounded diagnostic below separates direct model connectivity from the unreliable OpenCode agent path. The catalog response contained 121 models.
The existing OpenCode auth-store credential works when supplied to the custom
provider's configured `TOKENROUTER_API_KEY` environment reference. The secret
was not printed or persisted.

OpenCode default output mode completed a short `OK` generation in 10,332.3 ms.
OpenCode JSON-event mode did not terminate in 60,144.7 ms. The same existing
repository-scout fixture, with the same prompt contract and minimal reasoning
variant, timed out in 60,825.9 ms. Token counts, tool calls, diff quality, and
validation are therefore `UNAVAILABLE` for role scoring. A direct TokenRouter
stream probe completed, but it is supplementary evidence and is not used as an
OpenCode role score.

**Kimi role scores:**

| Role | Evidence | Decision |
|---|---|---|
| SCOUT | 0.0; full-fixture timeout, one attempted role trial | Rejected |
| RESEARCH | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| REVIEW | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| LARGE_CONTEXT | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| NARROW_BUILD | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| NORMAL_BUILD | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| TYPESCRIPT | UNAVAILABLE; alias of narrow build | Rejected pending evidence |
| GODOT | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| DATA | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |
| SIMULATION | UNAVAILABLE; stopped after compatibility failure | Rejected pending evidence |

Kimi is not promoted to any automatic route. It is not currently proven as a
free coder, normal-build model, large-context model, or deep challenger. The
registry records the model as `MEASURED_CONNECTIVITY_ONLY`, with billing,
quota, and full-fixture reliability still unknown.

### Mistral Authentication Check

Native OpenCode generation succeeded for `codestral-latest` and
`mistral-small-latest`. Both probes reported non-zero model cost
(`0.0041103` and `0.0020556` respectively). Free status was not verified, so
neither model was used for free-role benchmarking or automatic routing.

### Cursor Deep Comparison

The supported `cursor.exe` 3.15.6 CLI exposes workspace/window operations but
no headless model-execution or model-selection command. The requested three
paired Luna Max versus Sol Medium trials were therefore not run. `/deep`
remains GPT-5.6 Sol Medium. No Cursor model change is justified.

### Phase 2 Routing Decision

- **Routes promoted:** none in this activation pass.
- **Routes still shadow:** the prior MiMo scout/narrow-build and DeepSeek
  research/data recommendations remain shadow-only because provider billing
  safety is not independently hard-free; Cursor Auto remains normal build.
- **Routes rejected:** Kimi K3 Free for all requested automatic roles; Mistral
  native models as free routes; Luna Max as a `/deep` replacement.
- **Premium savings:** `UNAVAILABLE`. No paired premium baseline was run and
  no premium call was made.
- **Automatic paid spillover:** disabled.
- **Observed spend safety:** no automatic paid spillover occurred. Mistral
  probes returned reported non-zero costs; actual account charging is not
  authoritative from the local client and is recorded as `UNKNOWN`, not zero.

The machine-readable activation evidence is
`benchmarks/runs/phase2-live-activation-20260809.json`. The canonical registry,
model scores, JSON benchmark, and CSV now preserve these measured failures and
do not promote Kimi on model-name or free-label assumptions.


## Final Live Mesh Pass — 2026-08-09

### Kimi K3 Free diagnostic

The exact live model is `moonshotai/kimi-k3-free` through TokenRouter.

| Path | Result | Evidence |
|---|---|---|
| Direct TokenRouter | HEALTHY | HTTP 200; first byte 3,038.3 ms; total 3,238.9 ms; stream consumed |
| OpenCode minimal | COMPLETED | Valid `OK`; 12,135.3 ms |
| OpenCode narrow agent | UNRELIABLE | 180,126.8 ms timeout; no output, tool completion, file change, or validation |

The evidence points to the OpenCode agent/tool/timeout path. It does not establish that the Kimi model is poor. Kimi quality remains unproven. The route is **DIRECT-ONLY / SHADOW**, not automatic coding.

### Provider activation and safety

- **Groq:** configured client path, but OpenCode probes hit context/TPM overflow and direct HTTP probes returned 403. `BILLING_UNKNOWN`; automatic routing disabled.
- **Gemini:** direct catalog and generation returned 200. Current OpenCode models generated, but the client reported `0.0267675` and `0.004469` costs. `BILLING_UNKNOWN`; automatic routing disabled.
- **NVIDIA:** direct catalog/generation returned 200. OpenCode `gpt-oss-20b` reported cost `0`; Nemotron review reported `0.0102065`; one Qwen coder candidate returned HTTP 410 EOL. Classified `TEMP_FREE` with `BILLING_UNKNOWN`; automatic routing disabled.
- **GitHub Models:** GitHub authentication is present, but the current `/models` recheck returned 404. No inference route was enabled.
- **Mistral:** previous native probes reported `0.0041103` and `0.0020556`. Mistral is now `METERED`; every automatic route is disabled.
- **OpenRouter and OpenCode Zen:** catalog/free variants remain useful shadow candidates, but billing isolation is not proven. Automatic execution remains disabled.

### Free role winners

No new role winner was established in this pass. Prior measured candidates remain shadow-only:

- FAST / SCOUT: MiMo V2.5 Free.
- RESEARCH / DATA: DeepSeek V4 Flash Free.
- NARROW BUILD / TYPESCRIPT: MiMo V2.5 Free, one-fixture evidence only.
- REVIEW, LARGE_CONTEXT, NORMAL_BUILD, GODOT, UI, and SIMULATION: **NO QUALIFIED FREE MODEL**.

### Codex-native DEEP shootout

The comparison used `codex exec`, not Cursor. The installed highest Luna effort is `xhigh`; literal `max` is not a supported setting.

The bounded read-only shootout stopped after repeated Luna timeouts and a UTF-8 runner failure:

- Luna Max (`gpt-5.6-luna`, `xhigh`): 0/3 observed completions; 3/3 timeouts near 120 seconds before observable events; usage unavailable.
- Sol Medium (`gpt-5.6-sol`, `medium`): 2/2 process completions, but both runs refused to produce a verified plan because the benchmark forbade the command-based file-access route. Measured usage for these two completions: 81,695 input tokens, 854 output tokens, 574 reasoning-output tokens, including 35,328 cached input tokens.
- Five-task paired quality evidence is therefore **INCOMPLETE**. No model wins this shootout. `/deep` remains GPT-5.6 Sol Medium by continuity, not by a completed head-to-head victory.

Dedicated artifact: `benchmarks/CODEX-DEEP-SHOOTOUT.json`.

### Routing and billing decision

- Promoted: none in this pass.
- Shadow: MiMo scout/narrow/TypeScript; DeepSeek research/data; Kimi direct inference only.
- Rejected for automatic execution: Mistral, Groq, Gemini, NVIDIA, OpenRouter, OpenCode Zen, and GitHub Models (unavailable).
- Unchanged: Cursor Auto for normal build; GPT-5.6 Sol Medium for `/deep`; Codex for long bounded work.
- Automatic paid spillover: **DISABLED**.
- Client-reported metered costs were observed for NVIDIA and Gemini. The client-reported metered total is `0.0414435` in an unknown currency (NVIDIA `0.0102065` plus Gemini `0.0267675` and `0.004469`). Actual account debits are not observable locally and are recorded as `UNKNOWN`, not zero.

The machine-readable evidence is in `benchmarks/runs/final-live-pass-20260809.json`. The router architecture was not redesigned.


## Benchmark Harness Repair and Final Decisions — 2026-08-09

### Harness root cause and fix

The previous shootout had two independent validity failures:

1. Its read-only prompt explicitly prohibited commands, although Codex's available file-access path used commands. Sol therefore refused to verify files.
2. `workspace-write` attempted to launch the missing `codex-windows-sandbox-setup.exe` helper. This produced false tool failures.

`benchmarks/codex_harness.py` now pins the exact fixture cwd, permits the required file/tool actions, captures UTF-8 events without a Windows code-page crash, records first useful event time, and terminates only its owned process tree. It uses `danger-full-access` only inside disposable fixture copies because the installed workspace sandbox helper is unavailable.

Both sanity checks passed:

| Model | First useful event | Total | Tools | Validation |
|---|---:|---:|---:|---|
| GPT-5.6 Luna xhigh | 813 ms | 49,463 ms | 4 | PASS |
| GPT-5.6 Sol medium | 817 ms | 28,519 ms | 2 | PASS |

Each read the fixture, changed only `state.txt`, ran `validate.ps1`, and returned `VALIDATION_OK`.

### Valid three-task Codex shootout

Both models completed all three tasks and independently passed TypeScript/runtime or Python validation.

| Task | Luna | Sol | Winner |
|---|---|---|---|
| Root-cause promotion bug | Correct fix; 331,583 ms; 23 tool calls, 9 failed | Correct fix; 100,542 ms; 8 tool calls, 0 failed | Sol efficiency/reliability |
| Audited multi-file routing | Correct architecture; 412,416 ms; 27 tool calls, 5 failed | Correct architecture; 131,413 ms; 10 tool calls, 1 failed | Sol efficiency/reliability |
| Simulation calibration | Valid pressure fit; 468,194 ms; 31 tool calls, 6 failed | Valid exact pressure fit and centered baseline; 160,904 ms; 9 tool calls, 2 failed | Sol |

Aggregate measured results:

- Task success: Luna `3/3`; Sol `3/3`.
- Luna: 1,212,193 ms; 3,892,234 input tokens; 81 tool calls; 20 failed.
- Sol: 392,859 ms; 1,097,015 input tokens; 27 tool calls; 3 failed.
- Sol reduced wall time by 67.6%, input tokens by 71.8%, and failed tools by 85.0% without a correctness regression.

**Recommended Codex DEEP: GPT-5.6 Sol Medium. Confidence: HIGH.**

## Superseded by the final real-project battery (2026-08-09)

The Sol recommendation above is preserved as historical prior evidence. The
pre-registered `benchmarks/real-world-20260809` battery is now authoritative
for practical deep/long routing: Terra Medium completed 4/4 real tasks while
Sol Medium completed 3/4 and timed out on the Godot task. Sol remains the
lower-usage fallback; the router now selects Terra Medium for DEEP and LONG.

Artifact: `benchmarks/CODEX-DEEP-SHOOTOUT.json`.

### Kimi K3 direct and OpenCode diagnosis

OpenCode logs show the original agent path repeatedly emitted `permission=bash ... action=ask` requests. A noninteractive runner did not answer those requests. A temporary per-fixture permission-allow configuration was then tested without changing the user configuration; that run reached the TokenRouter but returned `gateway overloaded: too many concurrent requests` and produced no output or file change.

This is an OpenCode permission/bridge plus TokenRouter availability problem. Kimi remains **DIRECT-ONLY / SHADOW**. No further OpenCode agent retry was made.

Direct specialist calls using synthetic supplied context were not qualified:

- Reasoning: HTTP 200, but 700 completion tokens were consumed by reasoning with no visible answer.
- Review: provider HTTP error, then one bounded retry timed out.
- Research: provider HTTP error.

Kimi has no promoted direct reasoning, review, or research role. Direct connectivity remains healthy; model quality remains unproven.

### Billing reporting correction

Provider metadata is recorded as an **estimated cost signal**, not an account debit. Every affected record now separates:

- `estimatedCost` / `clientReported`;
- `actualDebit: UNKNOWN`;
- `billingStatus`.

Automatic paid spillover remains disabled. No billing configuration was changed.

Machine-readable repair evidence: `benchmarks/runs/codex-harness-repair-20260809.json`.
