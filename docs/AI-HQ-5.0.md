# AI HQ 5.0

AI HQ is a local-first terminal AI operating system that chooses the right model, context, skill and tool for each task while minimizing wasted AI usage.

```text
Task → Skills → Context → Route → Execute → Verify → Learn
```

4.5 already had classify → skills → route → cost preview → confirm → execute → verify → WHY. 5.0 keeps that loop and adds an optimizer, quality gates, sessions, policies, and honest efficiency reporting on top of the same providers, economy log, and skill YAML.

## Quickstart

```bash
python -m pip install -e .
python -m aihq
```

Type a task to **plan**. Nothing billed runs until you confirm with Enter. `python -m aihq ask "…" --yes` executes without a prompt. `python -m aihq route "…"` never executes.

`python -m aihq optimize` without a task audits recorded usage. With a task it compares the current plan to the cheapest sufficient alternative. `python -m aihq experiment "…"` compares cheap / balanced / quality / local plans without executing. `python -m aihq demo` and `python -m aihq showcase` are offline walkthroughs.

## Architecture

- `aihq/pipeline.py` — execution after confirmation
- `aihq/plan.py` — plan without a model call
- `aihq/routing.py` + `orchestrator/ai_router.py` — catalog routing
- `aihq/interpreter.py` — multi-label classification + deterministic check
- `aihq/optimizer.py` — cheapest sufficient alternative (heuristic unless the path is offline)
- `aihq/policy.py` — `config/policies/default.yaml`
- `aihq/gates.py` — quality thresholds and review levels 0–4
- `aihq/skills.py` + `config/skills/` — composable YAML skills
- `aihq/economy.py` / `budgetctl.py` — cost honesty and ceilings
- `aihq/sessions.py` — resume/checkpoint
- `aihq/tui.py` — terminal home + palette (`k`)

Browser `python -m aihq hq` is a secondary view over the same snapshot APIs. It does not own routing.

## Routing

Routing still uses the calibrated catalog. 5.0 adds:

1. Deterministic/local tools before any model (`try_no_model`)
2. Policy hits (budget guard, simple→local) with an explanation
3. A cheapest-sufficient **alternative** on every plan
4. Escalation only after a named gate fails (tests, confidence, verification)

Quality numbers on the optimize screen are **heuristic** unless the path is measured local/offline.

Unknown subscription EUR stays `UNKNOWN`. HQ will not invent invoices.

## Skills

Skills are YAML. Extra files in `config/skills/*.yaml` merge with `index.yaml`. A skill may declare trigger, prompt policy, validation, fallback, cost profile, and (in 5.0) context/model preference fields. There is no remote marketplace; `aihq skills` lists the local catalog.

## Efficiency

`python -m aihq usage` and `python -m aihq review` read the economy log. Scores are derived from cheap-path rate and recorded waste flags. Empty logs stay unlabeled.

## Providers

Keep adapters behind `ProviderHub`. Add a provider by implementing `aihq.plugins.ProviderPlugin` (`AIProvider`) and a registry row. Do not put secrets in YAML.

## Local AI

```bash
python -m aihq local status
python -m aihq local recommend
```

Recommend uses measured RAM/acceleration. It does not claim a model “runs well” without a lab measurement.

## Plugins

See `aihq/plugins.py` for Skill, Tool, Verifier, Pricing, Policy, Importer, and UI protocols. Discovery: `python -m aihq plugins`. Example plugins live under `extensions/`. Python is not imported until `plugins load`.

## Security

Confirmation policies: `python -m aihq control smart|manual|auto|strict`. HQ does not auto-commit. Shell/filesystem work stays behind existing tools and user confirmation. Secrets stay in `.env`.

## Troubleshooting

```bash
python -m aihq doctor
python -m aihq health
python -m aihq why
python -m aihq trace
```

Startup must not probe the cloud. Use `health --live` only when you want a probe.

## Contributing

See `CONTRIBUTING.md`. Tests must not start cloud or local model servers.
