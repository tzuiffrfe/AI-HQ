# Changelog

## 5.2.0 — 2026-08-17

Personal AI efficiency coach on the 5.1 engine. Core routing is unchanged.

- Prompt optimizer: analysis, improved / concise / coding-agent / reasoning versions, what changed and why.
- Context optimizer with MEASURED character reduction and UNKNOWN token savings.
- Need-AI check, cheapest sufficient, best-quality reasonable route, local/cheap/balanced/premium comparison with tradeoffs.
- Waste audit extras (premium overuse, repeated research) still from recorded logs only.
- Workflow coach (one or two improvements), stack advisor (subscription EUR UNKNOWN), response inspector, workflow compiler.
- Reusable recipes and evidence-backed missions with no XP/badges/streaks.
- Offline `demo need|prompt|audit` labeled DEMO DATA. First-run offers those three tools.
- Shareable sanitized report includes coach demos. Terminal panels stay sparse with contextual keys.

## 5.1.0 — 2026-08-17

Final productization pass on the 5.0 loop. Core routing is unchanged.

- Benchmark → optimize → recompare → showcase loop (`benchmark personal`, `optimize --all`, `benchmark personal --after`).
- Personal scorecard (`aihq score`) with `—` / UNKNOWN for missing evidence.
- Workflow audit (`aihq audit`) and before/after report with MEASURED / ESTIMATED / HEURISTIC / UNKNOWN.
- WHY NOT PREMIUM, COMPARE ROUTES (local/cheap/balanced/premium), optimize-this-task, prompt efficiency.
- Polished offline `aihq showcase` (six scenes) + `--markdown` + example project (`aihq demo project`).
- `aihq features`, `aihq privacy` (telemetry OFF), sanitized `aihq report`.
- Skill search/recommend/stats. Plugin create skeleton (not auto-enabled). Project AI profile + doctor.
- AI HQ Routing Bench (`aihq benchmark routing`, `benchmarks/showcase/`).
- Public control-layer evidence (`aihq benchmark evidence`, `docs/AI-HQ-EVIDENCE.md`).
- Observed AI profile (`aihq profile`) from recorded logs only.
- Retry intelligence, agent report, cost trace, context efficiency (UNKNOWN unless measured).
- Responsive terminal, accessibility labels, no HOME-screen cloud/repo scans.

## 5.0.0 — 2026-08-17

Local-first AI operating system on the 4.5 control loop.

- Distinct command-center home screen, status bar, command palette (`k`), and contextual key hints.
- Offline `aihq demo` / `aihq showcase` (no API keys). First-run onboarding; cloud setup is optional.
- Plugin discovery from `extensions/` with declared permissions. Python is not imported at startup.
- Skill builder (`aihq skills create`) and a larger YAML skill library.
- WHY includes cheaper/stronger alternatives. Traces include a timeline. Model catalog uses honesty badges.
- Product help (`aihq help`), settings, local hardware wizard, learn/build/agents surfaces.
- Home screen, command palette (`k`), and optimizer comparison on every plan.
- `aihq optimize` with no task is a usage coach from recorded logs; with a task it still compares routes.
- `aihq experiment` compares cheap / balanced / quality / local plans without executing.
- Personal routing from recorded outcomes (`aihq benchmark personal`, `aihq routing`).
- Multi-label task classification plus deterministic-first routing.
- Quality gates, review levels, declarative policies, sessions/checkpoints.
- Project profile, repo index, daily/weekly review, doctor, local hardware recommend.
- Skill library extensions (YAML only; no remote marketplace).
- Cost honesty unchanged: MEASURED / ESTIMATED / UNKNOWN.

## 4.5.0 — 2026-08-17

Terminal-first control center.

- Terminal-first control center: `python -m aihq` opens the interactive dashboard (stdlib only).
- Task planning and routing: classify → skills → route → cost/usage preview → WHY.
- Safer execution: TUI and `ask` plan first; Enter/`--yes` executes. `route` never executes. Opening the dashboard does not call models.
- Cost/usage preview with MEASURED / ESTIMATED / UNKNOWN labels. Estimated savings are labeled as estimates.
- Efficiency skills and playbook rules for cost-aware routing.
- WHY routing explanation for the selected plan and last trace.
- Local-first dashboard: no live cloud health checks at startup.
- Provider health normalization (`healthy` / `degraded` / `unknown` / `unconfigured` / `offline` / `error`) with configured vs live vs healthy.
- Optional `health --live` / `providers --live` stores last-known probes.
- Today’s spend uses the local calendar day; undated ledger rows are shown separately.
- Model catalog shows unmeasured scores instead of converting missing values to zero.
- Tests isolate `AIHQ_DATA` and refuse to start local model servers or make cloud calls.
- Open-source contributor infrastructure (MIT, CI, issue/PR templates).

Existing `chat`, `hq`, `mode`, `lab`, `benchmark`, and related commands remain available.
