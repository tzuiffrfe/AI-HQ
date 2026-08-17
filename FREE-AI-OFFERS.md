# Verified Free AI Capacity

Verified on **2026-08-09** and rechecked during Phase 2. These entries describe
documented allocations or directly observed zero-cost responses. They are bonus
capacity, not a core dependency. No offer was activated, renewed, or paid for by
this task.

| PROVIDER | OFFER | VALUE | START | EXPIRY | REQUIRES CARD? | AUTO-RENEWS? | MODEL ACCESS | LIMITS | SOURCE | VERIFIED DATE | STATUS |
|---|---|---:|---|---|---|---|---|---|---|---|---|
| Cerebras | New-account free credits | $5 | account creation | UNKNOWN | UNKNOWN | No subscription described | Cerebras powered models | Free tier is lower-rate; account values authoritative | https://www.cerebras.ai/pricing | 2026-08-09 | MANUAL CLAIM AVAILABLE |
| Google Gemini | Free API tier | Account/model dependent | existing or new AI Studio project | UNKNOWN | No billing needed for free tier; account state UNKNOWN | No paid renewal unless billing is enabled | Current Gemini free-tier models | RPM/TPM/RPD vary; RPD resets midnight Pacific | https://ai.google.dev/gemini-api/docs/rate-limits | 2026-08-09 | ACTIVE |
| Groq | Free plan | Account-dependent rate limits | existing or new account | UNKNOWN | UNKNOWN | Developer plan excluded | Current free-plan catalog | Example limits are documented; dashboard is authoritative | https://console.groq.com/docs/rate-limits | 2026-08-09 | ACTIVE |
| Mistral | Free API mode | Lowest evaluation limits | existing or new account | UNKNOWN | UNKNOWN | Scale excluded | Current Free-mode models | Exact org limits are account-specific | https://help.mistral.ai/en/articles/698531-why-am-i-hitting-api-rate-limits-and-how-do-i-increase-them | 2026-08-09 | ACTIVE |
| OpenRouter | Free variants and `openrouter/free` | 50 free-model API requests/day unless at least $10 credits were purchased | existing or new account | UNKNOWN | UNKNOWN | Paid credits intentionally not purchased | Live free catalog | Low limits and dynamic availability | https://openrouter.ai/docs/faq | 2026-08-09 | ACTIVE |
| GitHub Models | Included free, rate-limited usage | Account/Copilot-plan dependent | existing GitHub account | No expiry stated | No payment method needed while free usage remains | Paid use requires opt-in | Catalog temporarily unavailable during observed brownout | Live endpoint returned HTTP 410; recheck later | https://docs.github.com/en/billing/concepts/product-billing/github-models | 2026-08-09 | REJECTED |
| Hugging Face | Monthly Inference Provider credit | $0.10 Free users; $2 PRO users | existing account | Monthly reset | No paid use without purchase | No paid renewal described | Provider gateway | Too small for core coding | https://huggingface.co/docs/inference-providers/en/pricing | 2026-08-09 | ACTIVE |
| Cloudflare Workers AI | Workers Free allocation | 10,000 neurons/day | existing Free plan | Daily reset at 00:00 UTC | No; Workers Paid is separate | No paid upgrade made | Account model catalog | Exceeding allocation on Workers Paid is chargeable | https://developers.cloudflare.com/workers-ai/platform/pricing/ | 2026-08-09 | ACTIVE |
| OpenCode Zen | Free-tagged catalog variants | Model price shown as zero for listed free variants | account setup | UNKNOWN | Zen docs ask for billing details; do not assume no card | Paid gateway possible | Live Zen free IDs | No hard-free account guard verified | https://opencode.ai/docs/zen | 2026-08-09 | REJECTED_FOR_AUTO_ROUTE |
| NVIDIA Build / NIM | Developer or hosted trial access | UNKNOWN | manual account access | UNKNOWN | UNKNOWN | No activation | Live hosted catalog; NIM self-hosting | Free hosted quota not verified | https://docs.nvidia.com/nim/large-language-models/latest/get-started/index.html | 2026-08-09 | MANUAL CLAIM AVAILABLE |

## Phase 2 live observations

* OpenCode Zen returned 28 successful/failed benchmark attempts through the
  existing authenticated OpenCode client. Completed responses reported client
  cost `0`. This proves client reachability and observed zero cost for this run.
  It does **not** prove a hard no-billing guard, so automatic routing remains
  disabled (`BILLING_UNKNOWN`).
* The live Zen catalog exposed these free IDs at verification time:
  `deepseek-v4-flash-free`, `mimo-v2.5-free`, `ling-3.0-flash-free`,
  `ling-3.0-tiny-free`, `nemotron-3-ultra-free`, `north-mini-code-free`,
  `laguna-s-2.1-free`, and `longcat-2.0-free`. The list is dynamic.
* GitHub CLI authentication was present, but the live GitHub Models catalog
  returned HTTP 410 with a `github_models_retirement_brownout` response. It is
  not active for this benchmark or automatic routing.
* NVIDIA and OpenRouter catalogs were reachable. Their public catalogs are not
  proof of a free, authenticated generation path, so neither was benchmarked.

## Not treated as verified offers

Historical note (before the final pass): TokenRouter/Kimi K3 free was not confirmed because multiple TokenRouter services existed. The final pass identified the live endpoint and exact model, but price/quota remain unverified.
Kimi membership and Kimi API access remain separate. Temporary promotions and
community posts were not used as proof.


## Final live-pass corrections — 2026-08-09

- TokenRouter is now confirmed as `https://api.tokenrouter.com/v1` for this machine. The live model `moonshotai/kimi-k3-free` produced a healthy direct stream, but its price/quota remains unverified. It is **DIRECT-ONLY / SHADOW**, not a verified hard-free automatic offer.
- GitHub Models was rechecked after the earlier 410 and returned 404 for `/models`; no route is active.
- NVIDIA direct generation is healthy, but the client reported a non-zero Nemotron cost (`0.0102065`). Developer free access is therefore treated as **TEMP_FREE / BILLING_UNKNOWN**, not automatic.
- Gemini direct generation is healthy, but OpenCode reported non-zero costs (`0.0267675`, `0.004469`). It is **BILLING_UNKNOWN**, not automatic.
- Mistral probes reported non-zero costs (`0.0041103`, `0.0020556`); classify as **METERED** and keep automatic execution disabled.
