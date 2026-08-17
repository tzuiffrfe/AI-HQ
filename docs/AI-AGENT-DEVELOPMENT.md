# AI-assisted development on AI HQ

How coding agents (Cursor, Codex, Claude Code, OpenCode, etc.) should work on this repository.

## Before you edit

1. Read `AGENTS.md`, `README.md`, and `docs/AI-HQ-EVIDENCE.md`.
2. Confirm you are in the **AI-HQ repository root**, not a parent home-directory git repo.
3. Run `git status` and inspect only files under this project.
4. Search for existing patterns before adding helpers (`Grep`, `config/skills/`, `extensions/`).

## Preserve architecture

- **Planner first:** `plan_task()` in `aihq/plan.py` must stay the single planning path.
- **Coach layer:** `aihq/coach.py` and `aihq/prompt_opt.py` compose the planner — do not fork routing.
- **Confirm before execute:** TUI and `ask` plan; only `--yes` or Enter after confirm runs `pipeline.py`.
- **No startup cloud probes:** dashboard, onboarding, and `doctor` stay local unless `--live` is explicit.

## Scope discipline

- One bounded change per session.
- Prefer extending YAML (`config/`) over new Python frameworks.
- Do not add dependencies without a clear, reviewed need (stdlib-first is a product invariant).

## Honesty requirements

Every metric in UI or docs must be labeled:

| Label | Meaning |
| --- | --- |
| MEASURED | From logs, deterministic execution, or counted characters |
| ESTIMATED | Catalog math, chars/4 token guess |
| HEURISTIC | Rule-based coaching, not a measured eval |
| UNKNOWN | Not derivable — show `—` or UNKNOWN, never 0 |

**Forbidden without evidence:**

- "Saves €X" or "% cheaper"
- "Quality score" from catalog `quality_floor`
- "Beats Claude/Codex/Gemini"
- Fake test counts or benchmark pass rates

Update `docs/AI-HQ-EVIDENCE.md` only after running `python -m aihq benchmark evidence --write`.

## Testing

```bash
python -m pip install -e .
python -m unittest discover -s tests -q
python -m compileall -q aihq tests
```

Add tests for new coach commands, formatters, and audit logic. Tests use `AIHQ_TEST=1` and isolated `AIHQ_DATA` — do not read the developer's real `data/`.

For routing changes, run:

```bash
python -m aihq benchmark routing
```

## Skills and plugins

- Use existing skills when simulating workflows; do not load the memory database into agent chat unless the task requires it.
- Plugins list from YAML only until `plugins enable` + `plugins load`.
- New plugins must declare filesystem/network/shell/credentials in `plugin.yaml`.

## Documentation

- Update `README.md` for user-visible commands.
- Update `CHANGELOG.md` for releases.
- Keep `CONTRIBUTING.md` and issue templates aligned with actual commands.

## Public repository safety

Before any commit intended for GitHub:

```bash
git status --ignored --short
```

Ensure `.gitignore` excludes `data/`, `.env`, `config/accounts.yaml`, and `benchmarks/real-world-20260809/`.

Do not print discovered secrets in agent output. If you find a key in the tree, remove it and add a gitignore rule — do not paste the value.

## Pull request checklist

- [ ] Tests pass offline
- [ ] No secrets or home paths in diff
- [ ] No invented benchmark or savings claims
- [ ] Docs updated if CLI/TUI surface changed
- [ ] `MEASURED` / `UNKNOWN` labels preserved in new metrics

Human review is required for all AI-assisted PRs.
