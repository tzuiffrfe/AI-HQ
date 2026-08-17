# Privacy

Telemetry is **OFF** by default. AI HQ does not phone home.

```bash
python -m aihq privacy
```

| Topic | Policy |
| --- | --- |
| Telemetry | Local `data/model-telemetry.json` only. Not uploaded. |
| Cloud calls | Never at HOME, demo, showcase, plan, or audit. Only after you confirm a non-offline plan. |
| Credentials | `.env` or OS store. Never YAML. Reports redact keys. |
| Plugins | Declared permissions. Python is not imported until `plugins load`. |
| Public reports | Strip home paths, secrets, account identifiers, private repo names. |

Growth comes from usefulness, not tracking.
