# AI HQ

## The terminal-native control layer for your AI workflow.

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-362%20offline%20passing-brightgreen)](tests/)
[![Version](https://img.shields.io/badge/release-5.2.0)](CHANGELOG.md)

> Most AI tools ask **“which model should I use?”**  
> AI HQ asks **“do I need AI for this at all?”**

AI HQ decides whether AI is needed, then chooses the right **tool, skill, context, model, and verification** strategy — while teaching you to waste less.

```bash
python -m pip install -e .
python -m aihq showcase
```

Then open the command center:

```bash
python -m aihq
```

![AI HQ terminal home — calculator route, AI usage NONE](docs/assets/hero-terminal.svg)

---

## 30-second demo

**No API key required.**

```bash
python -m aihq showcase
python -m aihq demo
```

Coach demos (labeled **DEMO DATA**, offline):

```bash
python -m aihq demo need      # Do I need AI?
python -m aihq demo prompt    # Prompt optimizer
python -m aihq demo audit     # Workflow audit
```

You should see the “aha” in the first scene: **AI: NOT NEEDED** for `What is 15% of 80?` — calculator route, €0.00 **MEASURED**.

Record your own GIF: [`docs/assets/README.md`](docs/assets/README.md).

---

## One concrete example

```bash
python -m aihq need "What is 15% of 80?"
python -m aihq route "What is 15% of 80?"
```

| | |
|---|---|
| Needed | **No** |
| Route | `hq-offline` / calculator |
| AI usage | **None** |
| Cost | €0.00 **MEASURED** |

Plan with `route` or the TUI. Execute only after you confirm.

---

## Why AI HQ?

**Traditional workflow**

```text
Task → model
```

**AI HQ**

```text
Task
  ↓
Need AI?
  ↓
Tool
  ↓
Skill
  ↓
Context
  ↓
Model
  ↓
Verify
```

HQ tries to **minimize unnecessary AI usage**. Premium models are an escalation, not a default.

---

## Evidence

Verified in this repository (offline, plan-only where noted):

| Claim | Status |
| --- | --- |
| Unit tests | **362** passing (`python -m unittest discover -s tests -q`) |
| Routing bench | **7/7** passed, unnecessary premium **0** |
| Deterministic-first | Calculator/git tasks → tool route, no model call |
| Demo / showcase | Offline, no API keys |
| Telemetry | **OFF** by default |
| Subscription EUR | **UNKNOWN** (not invented) |

Full report: [`docs/AI-HQ-EVIDENCE.md`](docs/AI-HQ-EVIDENCE.md)

Reproduce:

```bash
python -m aihq benchmark evidence
python -m aihq benchmark routing
```

We do **not** claim HQ beats Claude, Codex, or Gemini on raw intelligence, or that it saves a specific € amount.

---

## Routing benchmark

> Measures **AI HQ's control decisions** (tool vs model, skills, verification) — **not** raw LLM intelligence.

```bash
python -m aihq benchmark routing
python -m aihq benchmark routing --markdown
```

Current routing bench: **7/7** passed (MEASURED, plan-only). See [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md).

---

## Quick examples

```bash
# Need AI?
aihq need "git status"

# Prompt optimizer
aihq prompt "fix my code and explain everything in detail"

# Context optimizer
aihq context "..."

# Cheapest / best reasonable route
aihq cheap "implement a small python helper"
aihq best "find root cause in this stack trace"

# Workflow audit (your economy.jsonl only)
aihq audit

# Stack overlap
aihq stack

# Interactive command center
aihq

# Offline walkthrough
aihq showcase
```

---

## Features

| Feature | What it does |
| --- | --- |
| Need-AI | Decides whether AI is necessary |
| Routing | Tool → skill → context → model → verify |
| Prompt optimizer | Improves prompts; labels what changed |
| Context optimizer | Drops irrelevant context; MEASURED chars |
| Audit | Finds workflow waste from **recorded logs only** |
| Coach / stack | Habits, provider overlap; subscription EUR UNKNOWN |
| Skills | Reusable YAML task strategies |
| Plugins | Local extensions with declared permissions |
| Research | Structured research workflow |
| Local AI | Local-first when installed |
| Agents | Long-running workflows; 1 agent default |
| Benchmarks | Control-layer routing evaluation |
| Privacy | Local-first; telemetry OFF |

```bash
python -m aihq features
```

---

## Who is this for?

**If you use ChatGPT all day** — avoid premium AI on trivial tasks (math, git status, formatting).

**If you use Claude / Codex / Cursor** — a separate **workflow control layer** around them: plan, WHY, audit, coach.

**If you use local models** — decide when local inference is enough vs when cloud is justified.

**If you build software** — routing, skills, context budgets, verification gates.

**If you research** — cheap extract before premium synthesis; no invented citations.

**If you experiment with AI** — compare local / cheap / balanced / premium **without executing**.

---

## Why it feels different

- It can choose **no AI**.
- It **explains** routes (WHY, traces).
- **MEASURED / ESTIMATED / HEURISTIC / UNKNOWN** — never fake invoices or quality scores.
- **Cheapest sufficient** model, not the most famous one.
- Context is a **budget**, not a dump.
- **Verify** before escalating to premium.
- Learns from **your recorded workflow** (when you have logs).

---

## Works alongside your AI tools

AI HQ is a **neutral control layer**. It is not a formal partner product of any vendor.

Works alongside workflows that use:

- **Cursor** — plan/audit/coach beside the editor agent
- **Codex / Claude Code** — separate routing and efficiency coach
- **OpenCode** — CLI-first workflows
- **OpenRouter** — when registered in the provider catalog
- **Ollama** / local runtimes — when installed (`python -m aihq local status`)

Cloud accounts are **optional**. HQ runs offline for demo, showcase, routing bench, and coach tools.

---

## Install

```bash
git clone https://github.com/tzuifx80/AI-HQ.git
cd AI-HQ
python -m pip install -e .
python -m aihq
```

Python **3.11+**. Stdlib-only install. No required third-party packages.

---

## Skills

```bash
python -m aihq skills search coding
python -m aihq skills recommend "refactor this repository"
python -m aihq skills create review-diffs --goal "Review the changed path" --trigger coding
```

YAML under `config/skills/`. See [`docs/SKILLS.md`](docs/SKILLS.md).

---

## Plugins

```bash
python -m aihq plugins
python -m aihq plugins show git-tools
python -m aihq plugins create echo_lab
```

Each plugin declares **filesystem / network / shell / credentials** before enable. See [`docs/PLUGINS.md`](docs/PLUGINS.md) and [`extensions/README.md`](extensions/README.md).

---

## Privacy

- Telemetry **OFF** by default — no phone-home channel.
- Local logs under `data/` (gitignored).
- `python -m aihq privacy`
- Public reports sanitize paths and secrets: `python -m aihq report --markdown`

---

## Architecture

```text
TUI / CLI  →  plan.py (no model call)
           →  coach.py / prompt_opt.py (offline tools)
           →  pipeline.py (after confirm)
           →  providers / economy / skills / memory
```

Docs: [`docs/AI-HQ-5.2.md`](docs/AI-HQ-5.2.md), [`docs/EXTENDING.md`](docs/EXTENDING.md), [`AGENTS.md`](AGENTS.md).

---

## Contributing

Human and **AI-assisted** contributions welcome — with tests, no secrets, no fake benchmarks.

- [`CONTRIBUTING.md`](CONTRIBUTING.md)
- [`docs/AI-AGENT-DEVELOPMENT.md`](docs/AI-AGENT-DEVELOPMENT.md)
- [`AGENTS.md`](AGENTS.md)

**Ideas:** provider adapters, skills, plugins, local integrations, benchmark fixtures, TUI polish, editor/shell integrations, docs.

```bash
python -m unittest discover -s tests -q
```

---

## Limitations

- Token counts: **UNKNOWN** without a tokenizer (`chars/4` is **ESTIMATED**).
- Catalog `quality_floor`: routing heuristic, not an eval score.
- Workflow audit needs `economy.jsonl` — empty log → **UNKNOWN**, not 0.
- **DEMO DATA** never mixed into real `aihq audit`.
- Offline benches do not prove live model quality.

---

## License

MIT — see [`LICENSE`](LICENSE).
