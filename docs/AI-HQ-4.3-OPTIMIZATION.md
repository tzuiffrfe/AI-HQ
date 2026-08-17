# AI HQ 4.3 optimization report

Date: 2026-08-14. Overlay on calibrated 4.2. Superseded as the *latest* overlay by `docs/AI-HQ-4.4-ARCHITECTURE.md`; 4.3 measurements below remain the offline economy baseline.

## Measured (offline HQ engine)

Same 8-prompt economy workload as 4.2:

| Mode | model_calls | paid_calls | cache_hits | tokens_out | reportable EUR |
| --- | ---: | ---: | ---: | ---: | ---: |
| naive | 8 | 0 | 0 | 158 | 0 MEASURED |
| smart / balanced / quality | 4 | 0 | 1 | 126 | 0 MEASURED |
| cheap (alias of ultra_free) | arithmetic → deterministic, 0 model calls | 0 | — | 1 | 0 MEASURED |

SMART vs naive: **50% fewer model calls**, **20% fewer output tokens** on this fixture. Paid spillover still off. Do not treat this as an invoice delta.

Simple-task prompt budget is now 400 tokens vs 900 previously. Casual compile in health: 143 estimated tokens, coding module still omitted.

Unit tests: **115 passed** (`python -m unittest discover -s tests`). `python -m aihq health` → `ok: true`.

## Not measured this pass

Live Qwen Cloud, Unsloth Studio, Ollama, llama.cpp, Muse Glimmer inference, and Codex billed usage. Local-lab last report still says 27B/30B **do not fit** this machine's envelope. Those models stay `auto_route: false`.
