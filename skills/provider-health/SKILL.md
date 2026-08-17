---
name: provider-health
description: Inspect provider availability and circuit-break unhealthy endpoints without generation calls.
compatibility: codex, cline, opencode
---

Use lightweight catalog or health endpoints. Never print credentials. Classify auth, 401/403, 429, 5xx, timeout, removed model, and malformed response separately. On repeated failure mark the provider degraded until a reset timestamp. Do not hammer a failing endpoint.
