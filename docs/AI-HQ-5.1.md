# AI HQ 5.1

Productization pass on the 5.0 control loop. The core planner, providers, economy log, and skill YAML are unchanged.

Thesis: **AI HQ decides whether AI is needed at all, then chooses the right tool, skill, context, model and verification strategy — while minimizing wasted AI usage.**

## Loop

```bash
python -m aihq benchmark personal
python -m aihq optimize --all
python -m aihq benchmark personal --after
python -m aihq audit
python -m aihq score
python -m aihq showcase
```

Change labels: `MEASURED` / `ESTIMATED` / `HEURISTIC` / `UNKNOWN`. Missing scores are `—`, never `0`.

## New surfaces

| Command | What it is |
| --- | --- |
| `aihq audit` | Ranked workflow improvements from recorded logs |
| `aihq optimize --all` | Quick / medium / optional; apply is opt-in and non-destructive |
| `aihq score` | Personal scorecard |
| `aihq benchmark routing` | AI HQ Routing Bench |
| `aihq benchmark evidence` | Naive vs AI HQ control-layer report |
| `aihq profile` | Observed workflow bands from recorded logs |
| `aihq features` | What HQ can do |
| `aihq privacy` | Telemetry OFF, storage, plugin permissions |
| `aihq report --markdown` | Sanitized public report |
| `aihq demo project` | Synthetic failing-test repo |
| `aihq skills search` / `recommend` | Discovery |
| `aihq plugins create` | Safe skeleton, not enabled |

See `docs/PRIVACY.md`, `docs/BENCHMARKS.md`, `docs/SKILLS.md`, `docs/PLUGINS.md`.
