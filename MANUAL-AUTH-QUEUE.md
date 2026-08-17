# Manual Authentication Queue

Maximum ten items. Ranked by expected useful capacity divided by setup effort.
No account was created and no billing was enabled.

1. **GitHub Models** — GitHub CLI auth is present, but the live catalog returned
   HTTP 410 (`github_models_retirement_brownout`) during this verification. Do
   not retry repeatedly. Recheck the official catalog after the brownout ends;
   confirm paid use remains disabled before any call. Gain: rate-limited model
   comparison and short reviews. Card: not required for free use. Charge risk:
   blocked after quota when paid use is disabled.
2. **Google Gemini API** — Create or select a Google AI Studio project and create
   a free-tier key. Do not link billing. Gain: fast scouting and large-context
   research. Card: not required for free tier. Charge risk: billing must remain
   unlinked.
3. **Groq** — Create a Free-plan API key and verify the Limits page. Gain:
   very-low-latency scout/review calls. Card: UNKNOWN. Charge risk: do not
   upgrade to Developer.
4. **Cerebras** — Claim the documented $5 new-account credit only if desired,
   then verify the account is hard-stopped before paid use. Gain: very-fast
   independent reviews. Card: UNKNOWN. Charge risk: credit exhaustion or tier
   upgrade.
5. **Mistral** — Create a Free-mode API key and verify org limits. Gain:
   contained code and research tasks. Card: UNKNOWN. Charge risk: do not use
   Scale or PAYG spillover.
6. **NVIDIA Build** — Sign in to Build/NIM only if hosted developer access is
   useful. Verify current free quota and terms before use. Gain: current NIM
   catalog and agentic candidates. Card: UNKNOWN.
7. **OpenRouter** — Verify an existing key and use only `openrouter/free` or
   `:free` IDs. Do not buy the $10 request-limit unlock. Gain: broad dynamic
   free catalog. Card: UNKNOWN. Charge risk: paid model selection.
8. **Cloudflare Workers AI** — Verify Free plan, account ID, and a hard daily
   stop. Gain: small local/privacy-friendly fallback. Card: not required for
   Free plan. Charge risk: Workers Paid overage.
9. **Hugging Face** — Verify the account's monthly credit. Gain: provider
   comparison only. Card: not required for included credit. Charge risk: paid
   top-up.
10. **TokenRouter / direct Kimi** — First identify the exact service and domain.
    Verify model list, Kimi K3 price, quota, and terms. Do not assume the local
    `tokenrouter` label means K3 is free. Gain is currently unknown.

## Exact next action

Complete only the first item that is worthwhile and currently available. Do not
create an account or add billing for this queue. Return to `ai refresh` after
manual auth. The router remains safe and useful in recommendation-only/shadow
mode.


## Final live-pass status correction — 2026-08-09

Current authenticated probes changed routing status without creating any new account: GitHub Models currently returns 404; Gemini and Groq client paths are billing/health unverified; NVIDIA is temporary free with billing unknown; Mistral is metered; TokenRouter Kimi K3 is direct-only with price unverified. No manual action is required for the existing direct Kimi diagnostic, and no paid action is authorized.
