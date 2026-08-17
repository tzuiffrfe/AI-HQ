# Benchmarks

Two honest surfaces:

## Personal

```bash
python -m aihq benchmark personal
python -m aihq optimize --all
python -m aihq benchmark personal --after
python -m aihq benchmark compare
```

Snapshots live under `data/benchmarks/personal/`. Missing workflow metrics stay UNKNOWN.

## AI HQ Routing Bench

```bash
python -m aihq benchmark routing
python -m aihq benchmark routing --markdown
```

Suite: `benchmarks/showcase/routing-bench.yaml`.

It measures **HQ's own decisions** on fixed prompts: tool vs model, skill selection, verification gates, unnecessary premium. It is not a universal LLM leaderboard and does not call cloud models.

## Control-layer evidence (naive vs AI HQ)

```bash
python -m aihq benchmark evidence
python -m aihq benchmark evidence --markdown
python -m aihq benchmark evidence --write
```

Suite: `benchmarks/evidence/tasks.yaml`. Report: `docs/AI-HQ-EVIDENCE.md`. Machine-readable: `benchmarks/evidence/results.json`.

The naive baseline sends every task to the default AI route. AI HQ uses the real planner. Monetary A/B stays UNKNOWN without live provider telemetry.

```bash
python -m aihq report --markdown
python -m aihq showcase --markdown
```
