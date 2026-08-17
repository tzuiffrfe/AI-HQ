# Extensions

AI HQ is extended through small, local files. There is no remote marketplace.

| Surface | Where |
| --- | --- |
| Skills | `config/skills/*.yaml` with a `skills:` list |
| Playbook | `config/skills/playbook.yaml` |
| Tools | `config/tools/catalog.yaml` + `aihq.plugins.ToolPlugin` |
| Providers | `aihq.plugins.ProviderPlugin` + `providers/provider-registry.json` |
| Models | `config/providers/capabilities.yaml` |
| Verifiers | `aihq.plugins.VerifierPlugin` |
| Policies | `config/policies/` + `aihq.plugins.PolicyPlugin` |
| Importers | `aihq.plugins.ImporterPlugin` |
| UI commands | `aihq.plugins.UICommandPlugin` |
| Plugins | `extensions/*/plugin.yaml` + `extensions/catalog.yaml` |

```bash
python -m aihq plugins create echo_lab
python -m aihq plugins
python -m aihq plugins show git-tools
python -m aihq plugins enable git-tools
python -m aihq plugins load git-tools
```

Listing reads YAML only. `load` imports Python from `extensions/` after enable. Capabilities (filesystem, network, shell, credentials) are shown before enable.

Shipped examples:

- `git-tools` — read-only git snapshot (never commits)
- `ollama-status` — last-known local fleet (does not start servers)
- `example-uppercase` — contributor stub (`uppercase: hello`)

See `docs/EXTENDING.md` and `aihq/plugins.py`.
