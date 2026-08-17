# Extending AI HQ

HQ is extended through local files. There is no remote marketplace. First extension in minutes:

```bash
python -m aihq skills create review-diffs --goal "Review the changed path" --trigger coding
python -m aihq plugins create echo_lab
```

## 1. Skill

`config/skills/review-diffs.yaml`:

```yaml
version: "5.1"
skills:
  - id: review-diffs
    purpose: Review the changed path
    when_to_use:
      - coding
    prompt_policy: Name defects with file and failure mode.
    validation: findings with severity
    fallback: list questions
    cost_profile: cheap
```

## 2. Plugin

```bash
python -m aihq plugins create echo_lab
python -m aihq plugins show echo_lab
```

Skeleton writes `plugin.yaml`, `tool.py`, a unittest, and README. **Not enabled.** Permissions default to NONE.

Minimal manifest:

```yaml
id: echo_lab
name: Echo lab
kind: tool
description: Echo the prompt. No network.
capabilities: []
filesystem: false
network: false
shell: false
credentials: []
entry: echo_lab.tool:EchoLabTool
```

## 3. Provider

Implement `aihq.plugins.ProviderPlugin` (`AIProvider`). Register in `providers/provider-registry.json`. Secrets in `.env` only.

```python
class OfflineEcho:
    id = "echo"
    def generate(self, request):
        return "offline"
```

## 4. Model definition

`config/providers/capabilities.yaml` row. Use `UNKNOWN` when you do not have a real rate. Do not invent benchmark scores.

```yaml
- id: my-local
  provider: ollama
  quality_floor: 0.4
  cost_input_per_m: null
  cost_output_per_m: null
```

## 5. Verifier

```python
class DiffVerifier:
    id = "diff-verifier"
    def verify(self, text, user_text, task):
        return {"ok": "TODO" not in text, "basis": "HEURISTIC"}
```

Register via a plugin manifest `kind: verifier`. Do not claim tests passed unless they ran.

## 6. Routing policy

`config/policies/default.yaml`:

```yaml
- id: budget_guard
  when: { budget.remaining_ratio_lt: 0.2 }
  prefer: local
  reason: low budget
  effect: avoid premium
```

Policies evaluate local facts. They do not call models.

## Adding a benchmark

`python -m aihq benchmark routing` is the AI HQ Routing Bench (HQ decisions, not an LLM leaderboard). Personal snapshots: `python -m aihq benchmark personal`. Do not commit fake scores.

## Tests

```bash
python -m unittest discover -s tests -q
```

Tests must not start cloud or local model servers.
