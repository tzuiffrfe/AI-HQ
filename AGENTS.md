# AGENTS.md — AI HQ

Instructions for coding agents (Cursor, Codex, Claude Code, OpenCode, etc.) working in this repository.

## What this is

AI HQ is a **local-first terminal AI efficiency coach**. It plans tasks without calling models until the user confirms. Core pipeline:

```text
tool → skill → context → model → verification
```

Version: **5.2.0** (`aihq/__init__.py`, `pyproject.toml`).

## Architecture (do not rewrite casually)

| Layer | Location | Role |
| --- | --- | --- |
| CLI / TUI | `aihq/cli.py`, `aihq/tui.py`, `aihq/terminal.py` | User surface |
| Plan (no model call) | `aihq/plan.py` | Classify, skills, route, cost preview |
| Coach (5.2) | `aihq/coach.py`, `aihq/prompt_opt.py` | Prompt/context/audit tools — offline |
| Execute | `aihq/pipeline.py` | After user confirmation |
| Routing / economy | `aihq/routing.py`, `aihq/economy.py` | Deterministic-first, logging |
| Skills | `config/skills/` | YAML catalog |
| Plugins | `extensions/` | Declared permissions; not imported at startup |
| Providers | `aihq/providers.py`, `providers/` | Optional cloud/local adapters |
| Tests | `tests/` | Offline by default (`tests/__init__.py` sets `AIHQ_TEST`) |

**Do not** replace the planner with a second agent stack. **Do not** add network calls to the home screen or onboarding.

## Commands

```bash
python -m pip install -e .
python -m unittest discover -s tests -q
python -m compileall -q aihq tests
python -m aihq showcase          # offline demo
python -m aihq demo need         # DEMO DATA
python -m aihq benchmark routing # control-layer bench
python -m aihq doctor
```

## Testing rules

- Tests must stay **offline** (no API keys, no live provider probes in CI).
- Preserve the full suite; add tests for new behavior.
- Label costs: `MEASURED` / `ESTIMATED` / `HEURISTIC` / `UNKNOWN`.
- **Never** invent benchmark scores, euro savings, or model quality numbers in code or docs.

## Privacy / public repo safety

**Never commit:**

- `.env`, `config/accounts.yaml`, cookies, tokens, API keys
- `data/**` (local economy logs, traces, caches)
- `benchmarks/real-world-20260809/` (local paths, large runs)
- Home-directory paths in user-facing docs

Run `git status` from **this repo root** (`AI-HQ/`), not the user's home git root.

## Extension conventions

- **Skill:** `config/skills/*.yaml` or `python -m aihq skills create`
- **Plugin:** `extensions/<id>/plugin.yaml` + optional Python; declare permissions
- **Provider:** `AIProvider` protocol + `providers/provider-registry.json`
- **Coach command:** add parser in `aihq/v5_cli.py`, formatters in `aihq/coach.py` or `aihq/prompt_opt.py`

Read `docs/EXTENDING.md`, `docs/AI-AGENT-DEVELOPMENT.md`, `docs/AI-HQ-EVIDENCE.md` before changing routing or benchmarks.

## Release discipline

- Bump `aihq/__init__.py` and `pyproject.toml` together.
- Update `CHANGELOG.md` with honest, verified claims only.
- Run full test suite before commit.
- Do not claim "beats Claude/Codex" or "% cheaper" without evidence in `docs/AI-HQ-EVIDENCE.md`.

## Current verified baseline (5.2 launch)

- **362** unit tests passing (offline)
- Routing bench: **7/7** passed, unnecessary premium **0** (plan-only, MEASURED)
- Demo/showcase: offline, no API keys
- Telemetry: **OFF** by default

Re-verify before citing numbers in docs.
