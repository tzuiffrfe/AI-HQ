# Plugins

Local `extensions/` only. No marketplace. Plugins are listed from YAML **without importing Python** until you explicitly enable and load.

```bash
python -m aihq plugins
python -m aihq plugins show git-tools
python -m aihq plugins create echo_lab
python -m aihq plugins enable echo_lab
python -m aihq plugins load echo_lab
```

`create` writes a skeleton with permissions **NONE**. It does **not** auto-enable.

## Shipped examples

| Plugin | Purpose | Filesystem | Network | Shell | Credentials |
| --- | --- | --- | --- | --- | --- |
| `git-tools` | Read-only git snapshot | read | no | no | no |
| `ollama-status` | Last-known local fleet status | read | optional | no | no |
| `example-uppercase` | Contributor stub | none | no | no | no |

Inspect a plugin:

```bash
python -m aihq plugins show git-tools
```

The screen shows NAME, PURPOSE, CAPABILITIES, PERMISSIONS, STATUS.

## Minimal plugin layout

```text
extensions/my-plugin/
  plugin.yaml      # id, permissions, entry
  tool.py          # optional Python (loaded only after enable)
```

`plugin.yaml` must declare capabilities honestly. HQ shows permissions before enable.

## Create a skeleton

```bash
python -m aihq plugins create my_plugin
```

Then edit `extensions/my_plugin/plugin.yaml` and implement the protocol in `aihq/plugins.py`.

See `extensions/README.md` and `docs/EXTENDING.md`.
