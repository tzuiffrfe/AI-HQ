# Skills

Skills are YAML. They constrain prompts and verification. They do **not** hijack the planner.

```bash
python -m aihq skills
python -m aihq skills search coding
python -m aihq skills recommend "refactor this repository"
python -m aihq skills create review-diffs --goal "Review the changed path" --trigger coding
python -m aihq skills stats
```

## Quick showcase

```bash
# Find skills for a task
python -m aihq skills search refactor

# Get recommendations from natural language
python -m aihq skills recommend "refactor a React app with tests"

# Author a new skill without Python changes
python -m aihq skills create my-skill \
  --goal "Summarize the diff" \
  --trigger coding \
  --cost cheap
```

Skills live under `config/skills/`. The TUI command `skills create <id>` writes YAML via `aihq/skill_builder.py`.

## Stats honesty

`skills stats` only lists skills that appear in recorded routing/outcome logs. Unused catalog skills are omitted — not shown as 0%.

See `docs/EXTENDING.md` for the YAML shape and `AGENTS.md` for agent conventions.
