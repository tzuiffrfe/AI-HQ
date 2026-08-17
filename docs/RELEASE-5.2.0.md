# AI HQ 5.2.0 — Release Report

**Release date:** 2026-08-17  
**Tag:** `v5.2.0`  
**Title:** Personal AI Efficiency Coach

## Summary

AI HQ 5.2 adds a personal AI efficiency coach on top of the existing 5.1 control layer. Core routing, planner, economy, and TUI architecture are unchanged. The release emphasizes offline coach tools, honest evidence labeling, and frictionless GitHub onboarding.

### Highlights

- Need-AI decision before any model call
- Prompt and context optimization (offline)
- Workflow audit and stack coaching
- Cheapest / best-quality route comparison with tradeoffs
- Skills and plugins (declared permissions)
- Offline `demo` and `showcase` — no API keys
- Evidence and routing benchmarks (plan-only, MEASURED)

## Verified tests

```text
python -m compileall -q aihq tests
→ exit 0

python -m unittest discover -s tests -q
→ Ran 362 tests in ~311s
→ OK
```

Environment: Python 3.11, Windows (`nt`), `AIHQ_TEST=1`, isolated `AIHQ_DATA` under temp.

## Benchmark results

### Routing bench (`python -m aihq benchmark routing`)

| Metric | Result |
| --- | --- |
| Tasks | 7 |
| Passed | **7/7** |
| Correct tool selection | 2/2 |
| Correct skill selection | 2/2 |
| Successful verification | 1/1 |
| Unnecessary premium | **0** |
| Basis | MEASURED, plan-only (`executed=False`) |

### Evidence bench (`python -m aihq benchmark evidence`)

| Metric | Naive | AI HQ |
| --- | ---: | ---: |
| AI calls (14 tasks) | 14/14 | 10/14 |
| Deterministic tasks to AI | 4/4 | **0/4** |
| Tool selection | 0/4 | 4/4 |
| Skill selection | 0/5 | 5/5 |
| Verification | 0/5 | 5/5 |
| Unnecessary premium | 0 | 0 |

Full report: [`docs/AI-HQ-EVIDENCE.md`](AI-HQ-EVIDENCE.md)  
Fixture JSON: [`benchmarks/evidence/results.json`](benchmarks/evidence/results.json)

## Demo / showcase

| Command | Result |
| --- | --- |
| `python -m aihq demo need` | OK — DEMO DATA, first scene shows AI not needed for calculator |
| `python -m aihq demo prompt` | OK — offline prompt optimizer |
| `python -m aihq demo audit` | OK — synthetic audit labeled DEMO DATA |
| `python -m aihq showcase` | OK — six-scene offline walkthrough |
| `python -m aihq showcase --markdown` | OK — markdown export |
| `python -m aihq audit` | OK — real audit from test data dir |
| `python -m aihq score` | OK — HEURISTIC/UNKNOWN labels preserved |
| `python -m aihq privacy` | OK — telemetry OFF |
| `python -m aihq features` | OK — capability listing |

TTY interactive home screen was **not** exercised in this release pass (non-TTY CI context).

## Public assets

| Asset | Path | Notes |
| --- | --- | --- |
| Hero terminal SVG | `docs/assets/hero-terminal.svg` | Generated from offline demo data |
| Hero terminal text | `docs/assets/hero-terminal.txt` | Plain-text companion |
| GIF recording guide | `docs/assets/README.md` | Manual steps — no fake GIF committed |

To record `showcase.gif`: follow `docs/assets/README.md`.

## Install

```bash
git clone https://github.com/tzuifx80/AI-HQ.git
cd AI-HQ
python -m pip install -e .
python -m aihq showcase
python -m aihq
```

Python 3.11+. Stdlib-only. No required third-party packages.

## Launch checklist

- [x] README hero, 30-second demo, evidence section
- [x] `AGENTS.md`, `docs/AI-AGENT-DEVELOPMENT.md`
- [x] Issue templates (bug, feature, provider, skill, plugin, benchmark, docs)
- [x] `.gitignore` excludes `data/`, local benchmark runs, secrets
- [x] Security scan before commit (no `.env`, no `accounts.yaml`, no home paths in tracked files)
- [x] CHANGELOG 5.2.0 entry
- [ ] `showcase.gif` — optional, record manually per assets README

## Known limitations

- Token counts remain **UNKNOWN** without a tokenizer (`chars/4` is **ESTIMATED**).
- Subscription EUR and live model quality: **UNKNOWN** unless measured from your logs.
- Workflow audit on empty `economy.jsonl` → **UNKNOWN**, not zero waste.
- Evidence bench is plan-only; does not prove live LLM output quality.
- Git commit hash in evidence report is **UNKNOWN** until published from a tagged release.

## Evidence links

- [`docs/AI-HQ-EVIDENCE.md`](AI-HQ-EVIDENCE.md)
- [`docs/AI-HQ-5.2.md`](AI-HQ-5.2.md)
- [`CHANGELOG.md`](../CHANGELOG.md)
- [`AGENTS.md`](../AGENTS.md)

## Trust

- No fake savings, stars, users, or testimonials
- Unknown economics remain **UNKNOWN**
- Telemetry **OFF** by default
- No provider superiority claims without controlled evidence in-repo
