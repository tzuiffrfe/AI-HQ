# Contributing

AI HQ is a local tool under active design. Small, reversible changes beat architectural rewrites.

## Before you start

1. Read `README.md`, `AGENTS.md`, `docs/AI-HQ-5.2.md`, and `docs/AI-HQ-EVIDENCE.md`.
2. Prefer extending `config/` over adding a parallel system.
3. Do not rewrite routing, providers, or the pipeline unless the current path is actually wrong.

## Dev loop

```bash
python -m pip install -e .[dev]
python -m unittest discover -s tests -q
python -m compileall -q aihq tests
python -m aihq showcase
python -m aihq benchmark routing
```

Optional: `python -m ruff check aihq tests` (dev dependency).

## Human contributions

- Open an issue (bug, feature, provider, skill, plugin, benchmark, docs).
- Keep PRs focused; include commands you ran.
- Label costs and metrics honestly.
- Never commit secrets or home-directory paths.

## AI-assisted contributions

Coding agents (Cursor, Codex, Claude Code, OpenCode, etc.) are welcome when:

- A human reviews the PR.
- Tests pass offline (`AIHQ_TEST=1` in the test harness).
- No secrets, API keys, or `config/accounts.yaml` in the diff.
- No invented benchmark numbers, euro savings, or model superiority claims.
- Changes follow `AGENTS.md` and `docs/AI-AGENT-DEVELOPMENT.md`.

Agents should inspect before modifying, preserve the planner/coach split, and update docs for new CLI commands.

## Extension points

| Surface | Where |
| --- | --- |
| Skill | `config/skills/*.yaml` or `python -m aihq skills create` |
| Plugin | `extensions/<id>/plugin.yaml` — see `extensions/git/` |
| Playbook | `config/skills/playbook.yaml` |
| Provider | `aihq/providers.py` + `providers/provider-registry.json` |
| Model catalog | `config/providers/capabilities.yaml` |
| Coach command | `aihq/coach.py`, `aihq/v5_cli.py` |
| Terminal | `aihq/tui.py`, `aihq/terminal.py` |

See `docs/EXTENDING.md`, `docs/SKILLS.md`, `docs/PLUGINS.md`.

## Benchmarks

- Routing bench: control-layer decisions only (`python -m aihq benchmark routing`).
- Evidence report: naive vs HQ (`python -m aihq benchmark evidence --write`).
- Do not add leaderboard-style LLM scores without measured live runs and clear labeling.

## Documentation

- README is the primary onboarding surface.
- Public claims must match `docs/AI-HQ-EVIDENCE.md` or be marked UNKNOWN.
- Launch assets live in `docs/assets/`.

## Rules

- Never commit `.env`, `config/accounts.yaml`, cookies, or API keys.
- Do not invent benchmark scores or euro invoices.
- Label `MEASURED` / `ESTIMATED` / `HEURISTIC` / `UNKNOWN` costs.
- Keep the terminal fast: dashboard code must not probe the network at startup.
- `python -m aihq ask "…"` plans; add `--yes` to execute without a prompt.
- Destructive agent actions stay behind confirmation.

## Pull requests

Use the PR template. Include:

- What changed and why
- Tests run (offline vs live)
- Whether docs/README were updated
