# Security

## Reporting

If you find a vulnerability in AI HQ, **do not open a public issue**.

Email or otherwise privately contact the repository owner. Include:

- a description of the issue
- reproduction steps against a local checkout
- impact (secret leak, unexpected network call, unsafe shell, etc.)

## Scope

In scope:

- secret leakage through logs, traces, the control center, or YAML
- unauthenticated local HTTP endpoints that execute tools
- path traversal or unexpected file writes
- command injection in provider/CLI wrappers

Out of scope:

- using HQ to talk to a model that then gives bad advice
- theoretical issues that require an already-compromised machine
- third-party model providers

## Secrets

- Never put API keys in YAML, JSON traces, or commits.
- `.env` and `config/accounts.yaml` are local.
- Traces pass through `aihq.secrets.redact`.

## Agent safety

HQ must not run destructive shell commands without confirmation. Do not weaken that for convenience.
