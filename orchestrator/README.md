# AI-HQ Router

AI-HQ Router is an optional, file-backed routing and provider-discovery CLI.
It does not replace Cursor, Codex, Cline, or OpenCode. The normal daily routes
remain unchanged. `route` is a dry recommendation; `run --execute` is explicit.

Identity, memory, communication, and the request lifecycle live in `aihq/`
(see `docs/AI-HQ.md`). `python -m aihq` does not replace this CLI.

## Commands

```powershell
.\orchestrator\ai.cmd route "Find where promotion logic lives."
.\orchestrator\ai.cmd route "Research current 2. Bundesliga transfers" --mode research
.\orchestrator\ai.cmd health
.\orchestrator\ai.cmd models
.\orchestrator\ai.cmd quota
.\orchestrator\ai.cmd refresh
.\orchestrator\ai.cmd benchmark
.\orchestrator\ai.cmd benchmark --live --budget 26
.\orchestrator\ai.cmd route "Find where promotion logic lives" --shadow
.\orchestrator\ai.cmd run "Review this diff" --mode review
```

`refresh` uses public catalog endpoints and only uses a configured environment
key when one is already present. It records status, counts, and timestamps. It
never prints or stores a key. It is a one-shot command. There is no daemon.

## Safety model

- Paid API spillover is disabled.
- A provider marked `UNKNOWN`, `FREE_WITH_OPTIONAL_PAID`, or `PAYG` is
  recommendation-only until a hard spend guard is verified.
- `run --execute` refuses a blocked route. Premium execution needs
  `--allow-premium` and is still subject to the selected client's own policy.
- Free OpenCode/Cline routes remain manual handoffs because launching a client
  without an explicit model binding could select a paid default.
- The router never reads browser cookies, passwords, or secret values.
- The registry stores model metadata and health summaries, not credentials.
- A failed quality attempt is not retried identically. Provider failures may
  use one bounded fallback; quality failures require a new route or a human.
- `--shadow` records only a task hash and the recommendation. It never launches
  a client or stores the task text.
- The live benchmark uses the existing OpenCode executable directly, a bounded
  free-call budget, read-only isolated fixtures, and zero premium calls. It
  records `UNAVAILABLE` rather than inventing a premium comparison.

## Route set

`FAST_FREE`, `SCOUT_FREE`, `RESEARCH_FREE`, `BUILD_BALANCED`, `BUILD_FREE`,
`DEEP`, `REVIEW_FREE`, and `LONG` are the only public route names. The resolver
is dynamic where a live catalog is available. Exact model names are not treated
as permanent facts.

## Shared skills

`skills/` is the canonical, lazy Agent Skills-compatible source. Existing
Codex and `.agents` skills are reused by name where they already cover the
behavior. The adapter map is in `skills/index.json`; no large prompt is loaded
at startup. OpenCode can discover an `.agents/skills` source, while Cline and
Codex can use the same files through a configured skills path or a reviewed
copy/junction. This repository does not mutate those home directories.

## Benchmark status

`benchmark` validates isolated fixtures and measures router overhead.
`benchmark --live` runs the bounded Phase 2 free-model suite when the existing
OpenCode client has a configured credential. It does not enable billing or
claim a premium saving without a paired baseline. See
`benchmarks/MULTI-MODEL-BENCHMARK.json`, `benchmarks/candidate-shortlist.json`,
and the report.
