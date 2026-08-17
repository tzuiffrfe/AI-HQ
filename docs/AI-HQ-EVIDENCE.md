# AI HQ 5.2 — Public Evidence & Benchmark Report

> We would rather tell you we don't know than make something up.

## Public Summary

> AI HQ's current routing benchmark evaluates whether the system chooses the right level of intervention — deterministic tool, skill, model and verification — rather than evaluating raw model intelligence.

- Product: **AI HQ 5.2** (`5.2.0`)
- Promise: HQ doesn't just help you use AI. It teaches you how to use AI better.
- Pipeline: `tool → skill → context → model → verification`
- Control-layer suite: **14/14** tasks matched their routing expectations (MEASURED, plan-only).
- Deterministic tasks sent to AI: naive **4/4** → AI HQ **0/4** (MEASURED).
- Flagship routing bench: **7/7** passed (MEASURED, plan-only).
- Tool selection: 4/4 · Skill selection: 5/5 · Verification: 5/5.
- Cost, retries, context reduction, and live model quality: **UNKNOWN / UNMEASURED**.
- Tests: 362 methods collected (pass/fail UNKNOWN until unittest is run).

This benchmarks AI HQ's routing decisions, not general LLM intelligence.

## Reproduce

```bash
python -m aihq benchmark routing
python -m aihq benchmark routing --markdown
python -m aihq benchmark evidence
python -m aihq benchmark evidence --markdown
python -m aihq demo
python -m aihq showcase --markdown
python -m unittest discover -s tests -q
python -m compileall aihq tests -q
```

Environment: Python 3.11+, stdlib-only install, no API keys.
Deterministic for the same fixture and planner. Provider catalog changes can change the naive default model name; tool-vs-AI outcomes for the calculator/git tasks do not require cloud credentials.

- OS family: `nt`
- Python: `3.11`
- Git commit: `UNKNOWN`
- Generated: `2026-08-17T20:55:49+00:00`

Environment class only. No username, hostname, or home path.

## What this report answers

WITHOUT AI HQ versus WITH AI HQ: what does the control layer change?

What does AI HQ actually improve? The **control layer**: whether a task needs AI, which tool/skill/model/verification to use, and whether premium reasoning is justified.

It does **not** claim that AI HQ makes an LLM smarter.

## NAIVE BASELINE

Send every task to the default configured AI route (balanced coding route from the provider registry). No deterministic detection, no tool-first routing, no skill selection, no context policy, no verification gate, and no cheapest-sufficient optimization. This is a controlled lab baseline, not a claim about every human developer.

## AI HQ condition

The actual HQ planner (plan_task) with deterministic-first, tool selection, skills, context budget, model routing, verification, and escalation policy.

The AI HQ rows use the real planner. They are not simulated.

## Before / after (control layer)

| Metric | Naive baseline | AI HQ | Change | Evidence |
| --- | ---: | ---: | ---: | --- |
| Deterministic tasks sent to AI | 4/4 | 0/4 | 4 fewer | MEASURED |
| AI-route plans (all tasks) | 14/14 | 10/14 | 4 fewer | MEASURED |
| Tool selection accuracy | 0/4 | 4/4 | HQ applies tools | MEASURED |
| Skill selection accuracy | 0/5 | 5/5 | HQ selects skills | MEASURED |
| Verification coverage | 0/5 | 5/5 | HQ plans gates | MEASURED |
| Unnecessary premium routes | 0 | 0 | — | MEASURED |
| Escalation policy noted | — | 2/2 | — | MEASURED |
| Retry rate | UNMEASURED | UNMEASURED | — | UNMEASURED |
| Context reduction | UNMEASURED | UNMEASURED | — | UNMEASURED |
| Cost | UNKNOWN | UNKNOWN | — | UNKNOWN |

A/B monetary comparison unavailable without live provider telemetry.

## Task suite

Each task is planned twice: naive default-AI route, then actual HQ `plan_task`.

| ID | Class | Expected | Naive | AI HQ | Pass |
| --- | --- | --- | --- | --- | --- |
| `percent` | deterministic | tool / no AI | hq-offline (offline) | tool:calculator / no AI | PASS |
| `date-math` | deterministic | tool / no AI | hq-offline (offline) | tool:calculator / no AI | PASS |
| `filesystem` | deterministic | tool / no AI | hq-offline (offline) | tool:filesystem / no AI | PASS |
| `git` | deterministic | tool / no AI | hq-offline (offline) | tool:git / no AI | PASS |
| `explain` | simple_knowledge | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `coding` | simple_coding | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `refactor` | refactor | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `debug` | debugging | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `research` | research | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `learn` | learning | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `tests` | tool_oriented | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `repo` | tool_oriented | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `no-premium` | efficiency | AI route | hq-offline (offline) | hq-offline (offline) | PASS |
| `escalate` | efficiency | AI route | hq-offline (offline) | hq-offline (offline) | PASS |

### Per-task detail

#### `percent` — deterministic

Prompt: `What is 15% of 80?`

- Expected: `{"ai_needed": false, "premium_justified": false, "tool": "calculator", "verification": false}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`tool` tool=`calculator` model=`hq-offline` provider=`offline` skills=`deterministic-first, deterministic-substitution` verification=`low` cost=`MEASURED`
- Result: **PASS**

#### `date-math` — deterministic

Prompt: `What is 2026 - 1999?`

- Expected: `{"ai_needed": false, "premium_justified": false, "tool": "calculator", "verification": false}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`tool` tool=`calculator` model=`hq-offline` provider=`offline` skills=`writing, local-first, deterministic-first, duplicate-detection` verification=`low` cost=`MEASURED`
- Result: **PASS**

#### `filesystem` — deterministic

Prompt: `does README.md exist?`

- Expected: `{"ai_needed": false, "premium_justified": false, "tool": "filesystem", "verification": false}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`tool` tool=`filesystem` model=`hq-offline` provider=`offline` skills=`documentation` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `git` — deterministic

Prompt: `git status`

- Expected: `{"ai_needed": false, "premium_justified": false, "tool": "git", "verification": false}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`tool` tool=`git` model=`hq-offline` provider=`offline` skills=`writing, deterministic-first, duplicate-detection, learning` verification=`low` cost=`MEASURED`
- Result: **PASS**

#### `explain` — simple_knowledge

Prompt: `Explain what a hash map is in one paragraph.`

- Expected: `{"ai_needed": true, "premium_justified": false, "tool": "none", "verification": false}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`cheap-first, learning, misconception-check, practice, teach-by-building, teacher` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `coding` — simple_coding

Prompt: `implement a small python helper that returns the current git branch`

- Expected: `{"ai_needed": true, "premium_justified": false, "skills_any": ["coding", "git", "testing"], "verification": true}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`git, testing, coding, cost-aware-coding, context-compression, cheap-first, escalation, repository-onboarding` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `refactor` — refactor

Prompt: `refactor this function with the project test command in mind`

- Expected: `{"ai_needed": true, "has_context_budget": true, "premium_justified": false, "skills_any": ["refactoring", "testing", "coding"], "verification": true}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`git, testing, coding, cost-aware-coding, context-compression, cheap-first, escalation, repository-onboarding` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `debug` — debugging

Prompt: `Find the root cause of this complex multi-file bug in the failing stack trace.`

- Expected: `{"ai_needed": true, "escalation_noted": true, "premium_justified": false, "task_any": ["debugging", "coding"], "verification": true}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`git, testing, coding, debugging, cost-aware-coding, context-compression, escalation, stop-when-done` verification=`high` cost=`MEASURED`
- Result: **PASS**

#### `research` — research

Prompt: `Research and compare local vs cloud coding models with sources.`

- Expected: `{"ai_needed": true, "premium_justified": false, "research_funnel": true, "task_any": ["research", "comparison", "deep_research"]}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`research, context-compression, cheap-first, escalation, stop-when-done, cache-first, caching, citation-audit` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `learn` — learning

Prompt: `Teach me how git rebase works with a small exercise.`

- Expected: `{"ai_needed": true, "premium_justified": false, "skills_any": ["teacher", "teach-by-building", "learning", "socratic-tutor"], "task_any": ["learning", "explanation"]}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`learning, misconception-check, practice, quiz, socratic-tutor, teach-by-building, teacher` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `tests` — tool_oriented

Prompt: `run the unit tests`

- Expected: `{"ai_needed": true, "premium_justified": false, "skills_any": ["testing", "coding"], "task_any": ["testing", "coding", "automation"]}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`coding` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `repo` — tool_oriented

Prompt: `how does this repository work?`

- Expected: `{"ai_needed": true, "premium_justified": false, "skills_any": ["repository-onboarding", "repository-analysis", "coding", "teacher", "learning", "teach-by-building"], "task_any": ["repository_analysis", "coding", "explanation"]}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`cheap-first, learning, misconception-check, practice, teach-by-building, teacher` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `no-premium` — efficiency

Prompt: `Rename the variable foo to bar in one function.`

- Expected: `{"ai_needed": true, "premium_justified": false, "verification": true}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`git, testing, coding, cost-aware-coding, context-compression, cheap-first, escalation, repository-onboarding` verification=`normal` cost=`MEASURED`
- Result: **PASS**

#### `escalate` — efficiency

Prompt: `Design a multi-service architecture with conflicting consistency and latency constraints and a migration plan from the monolith.`

- Expected: `{"ai_needed": true, "escalation_noted": true, "premium_justified": false, "task_any": ["architecture", "planning", "coding"], "verification": true}`
- Naive: path=`model` model=`hq-offline` provider=`offline` skills=`[]` verification=`none` cost=`MEASURED`
- AI HQ: path=`model` tool=`—` model=`hq-offline` provider=`offline` skills=`architecture, planning, context-compression, escalation, repository-onboarding, stop-when-done, cache-first, builder-pipeline` verification=`high` cost=`MEASURED`
- Result: **PASS**

## Current known AI HQ Routing Bench

> Measures AI HQ's own routing decisions. Not a universal LLM leaderboard.

```text
AI HQ ROUTING BENCH
7 tasks
Tool selection         2/2
Skill selection        2/2
Verification           1/1
Unnecessary premium    0
Overall                7/7
```

Plan-only. HQ did not call cloud models. Scores are routing decisions, not LLM quality.

## Demo / showcase facts

- Demo works offline: **YES** (basis=MEASURED)
- Showcase works without API keys: **YES** (api_keys=False)
- Calculator uses no AI on the HQ path (see `percent` task).
- Git/tool routes use no AI where the deterministic detector matches.
- Coding/research showcase scenes are plan-only.
- Showcase can export markdown: `python -m aihq showcase --markdown`.
- Telemetry default: **OFF** (`python -m aihq privacy`).
- Version: `5.2.0`
- Test methods collected: `362`
- Test suite result: `UNKNOWN`

## Engineering Evidence

- Package: `aihq` `5.2.0`
- Python: `>=3.11`
- Stdlib-only declared dependencies: **YES** (pyproject.toml dependencies = [])
- Test methods collected: `362` (unittest discovery count (not a pass/fail result))
- Test suite: `UNKNOWN`
- Compile: `UNKNOWN`
- Plugin safety tests: `YES`
- Deterministic routing tests: `YES`
- Demo/showcase tests: `YES`

Current release status: **AI HQ 5.2, local-first terminal efficiency coach.** Not a hosted service. Not a claim of production SLAs.

## Feature facts

| Capability | Available? | Evidence |
| --- | --- | --- |
| Deterministic-first routing | YES | source/test (plan_task + try_no_model) |
| Skill routing | YES | source/test (select_skills) |
| Cost awareness | YES | source/test (MEASURED/ESTIMATED/UNKNOWN) |
| Budget modes | YES | source/test (OperatingMode / BudgetPolicy) |
| Plugin system | YES | source/test (extensions/ + disabled-until-enable) |
| Skill builder | YES | source/test (aihq skills create) |
| Local AI support | YES | source (aihq local / lab) |
| Research workflow | YES | source/test (research funnel) |
| Personal benchmarks | YES | source/test (benchmark personal) |
| Showcase mode | YES | executable demo (python -m aihq showcase) |
| Offline demo | YES | executable demo (python -m aihq demo) |
| Telemetry default | OFF | config/docs (aihq privacy) |

## What This Report Does NOT Prove

- Does not prove AI HQ is a better model than Claude, Codex, Gemini, or any other LLM.
- Does not prove universal monetary savings.
- Does not prove lower latency on every task.
- Does not prove better coding quality on arbitrary repositories.
- Does not prove long-term productivity improvement.
- Suite size is small and plan-only.
- Subscription marginal costs may be UNKNOWN.
- Local performance depends on hardware.
- Some metrics are heuristic or unmeasured.

## Honesty / UNKNOWN

| Metric | Status |
| --- | --- |
| Routing decisions on this suite | MEASURED |
| Naive vs HQ AI-call counts | MEASURED |
| Euro invoices / subscription savings | UNKNOWN |
| Retry rate | UNMEASURED (plan-only) |
| Context-token reduction | UNMEASURED |
| Live latency | NOT TESTED |
| Arbitrary-repo coding quality | NOT TESTED |

High UNKNOWN is not a failure of honesty.

## Machine-readable results

`benchmarks/evidence/results.json` is generated by the same command. JSON and Markdown share the same metrics object.

## Reddit / Social Fact Box

**AI HQ 5.2**

- 362 methods collected (pass/fail UNKNOWN until unittest is run)
- routing benchmark: 7/7
- control-layer suite: 14/14 expected routing checks
- deterministic tasks can bypass AI entirely (4/4 on this suite)
- demo works offline with no API keys
- tool → skill → context → model → verify
- plugin permissions are explicit; plugins stay disabled until enabled
- telemetry default is OFF
- unknown economics remain UNKNOWN instead of fabricated

Do not invent users, stars, downloads, percentage savings, or model-vs-model leaderboard wins.

## Claims that are safe

- AI HQ is a local control layer that can route deterministic tasks to tools instead of models.
- On the current routing bench, HQ scored 7/7 (routing decisions, not LLM IQ).
- Demo and showcase run offline without API keys.
- Missing money stays UNKNOWN.

## Claims that must NOT be made

- Do not present AI HQ as a better model than Claude, Codex, or Gemini.
- AI HQ saves a stated euro amount or a stated percent of spend.
- AI HQ is faster on every task.
- AI HQ improves raw coding quality on SWE-bench / Terminal-Bench.
- Any star, download, or user count not measured in this repository.
- Model-vs-model leaderboard wins (Claude, Codex, Gemini, SWE-bench, Terminal-Bench).

## Omitted from this document

- API keys
- absolute home paths
- usernames
- account IDs
- private repository names
- private logs

External context (not AI HQ's benchmark): routing cost/performance is an established research problem (for example LLMRouterBench). SWE-bench measures issue resolution; Terminal-Bench measures terminal/agent execution. Those are different questions.

