# AI HQ 5.2

User-value expansion on the 5.1 control loop. The planner, providers, economy log, and skill YAML are unchanged.

Thesis: **AI HQ is useful even when you are not executing an AI task. It is a personal AI efficiency coach.**

> This doesn't just help me use AI. It teaches me how to use AI better.

## What is new

Coach tools sit on top of the existing router. They do not add a second engine.

| Command | What it is |
| --- | --- |
| `aihq need "…"` | Do I need AI? Deterministic / local / cheap / cloud |
| `aihq prompt "…"` | Prompt optimizer: analysis + improved / concise / coding-agent / reasoning |
| `aihq context "…"` | Context optimizer + optional reusable snapshot |
| `aihq cheap "…"` | Cheapest sufficient route |
| `aihq best "…"` | Highest-quality reasonable route |
| `aihq experiment "…"` | Local / cheap / balanced / premium + tradeoffs |
| `aihq audit` | Waste audit from recorded logs only |
| `aihq coach` | One or two habit improvements with evidence |
| `aihq stack` | Provider/model overlap; subscription EUR stays UNKNOWN |
| `aihq inspect "…"` | Response inspector |
| `aihq compile "…"` | Research → plan → implement → test → verify |
| `aihq recipes` | Coding, research, learning, debugging, hardware, game-dev, writing |
| `aihq missions` | Evidence-backed goals. No XP, badges, or streaks |
| `aihq profile` | Observed workflow: tasks, models, skills, habits, routing |
| `aihq report --markdown` | Sanitized shareable audit |
| `aihq demo need\|prompt\|audit` | Offline DEMO DATA. No API keys |

## Trust

Every metric is `MEASURED`, `ESTIMATED`, `HEURISTIC`, or `UNKNOWN`.

HQ will not invent money savings, quality scores, token reductions, or model performance.

## Offline demos

```bash
python -m aihq demo need
python -m aihq demo prompt
python -m aihq demo audit
python -m aihq showcase
python -m aihq benchmark routing
```

Synthetic rows are labeled `DEMO DATA`. Real `aihq audit` reads `economy.jsonl` only.

## First run

```
[1] Do I need AI?
[2] Optimize a prompt
[3] Audit my workflow
```
