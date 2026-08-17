# Skill Catalog

**Policy:** skills are optional specialists. Invoke one only when the task matches its trigger. Do not load or quote unrelated skill bodies. This catalog is documentation, not an auto-loaded prompt.

**Audit date:** 2026-08-08. **Trust rule:** local and official skills are preferred. Review third-party source, license, scripts, network behavior, dependencies, and file access before installation.

## Core

| Skill | Purpose | Trigger | Size | Source / trust | Overlap | Do not use |
|---|---|---|---:|---|---|---|
| `repo-scout` | Read-only repository map and minimum change surface | unknown location, owner, tests, or commands | 148 words | local `.codex/skills`; authored here | Cursor `/scout` | known one-file edit |
| `code-review` | Ranked correctness, security, performance, and scope review | review a diff or completed change | 513 | local Codex; trusted | `.agents` review skills | before an implementation exists |
| `preflight` | Read-only release/build/test gate | release or milestone review | 1,363 | local Codex; trusted | `verify-change`, `release-gate` concepts | routine edits |
| `research-provenance` | Save current facts with source, date, confidence | changing external facts or APIs | 142 | local `.codex/skills`; authored here | `research` | repository-only questions |
| `security-review` | Application security review | auth, secrets, trust boundaries, dependencies | 1,699 | local Codex; trusted | `.agents` OWASP reviews | ordinary UI/data edits |
| `unit-test` | Framework-aware test creation and verification | add coverage or test error paths | 1,819 | local Codex; trusted | TDD and test helpers | when existing tests already prove the change |

## Specialist

| Skill | Purpose | Trigger | Size | Source / trust | When not to use |
|---|---|---|---:|---|---|
| `refactor` | Behavior-preserving simplification | explicit refactor or duplication reduction | 540 | local Codex; trusted | `simplify-change` ideas | feature work with no duplication evidence |
| `design-to-code` | Translate a supplied design into existing UI architecture | design reference or screenshot is part of the task | 698 | local Codex; trusted | frontend design skills | plain bug fixes |
| `claudekit-frontend-design` | High-craft frontend implementation | greenfield or major visual surface | 566 | local Codex; trusted | `design-to-code`, UI review | small existing-style changes |
| `agents-sdk` | Cloudflare Agents SDK implementation | Agents SDK/Workers task | 1,235 | local Codex; specialist | `.agents` duplicate | non-Cloudflare work |
| `blender-superskill` | Reference-first Blender asset workflow | Blender asset task | 2,278 | local Codex; specialist | `.agents` duplicate | coding or UI tasks |

## Rare / plugin skills

`agent-orchestration-skill` is explicit-only and root-only. `documents`, `pdf`, `presentations`, `spreadsheets`, `template-creator`, `sites`, `browser`, `computer-use`, `google-calendar`, `slack`, and `visualize` are installed official/plugin capabilities; invoke them only for their named artifact or app. They are not universal coding context.

## Discovery and security decision

The local `.codex/skills` set already covers the requested review, testing, refactor, security, UI, research, and specialist categories. Two small local skills were added because no equivalent existed: `repo-scout` and `research-provenance`.

No third-party community skill was installed. The current OpenAI skills catalog marks its repository deprecated and points new plugin/skill authors to the plugin path. The Agent Skills format requires a `SKILL.md` with YAML frontmatter and supports progressive loading; skill bodies should stay small. The skills.sh directory warns that popularity and automated audits do not guarantee safety. These facts support local, reviewed, lazy use rather than broad installation.

The optional AI-HQ Router adds a canonical `skills/` tree with 18 lazy, portable
specialist definitions and an adapter index. Existing Codex/.agents skills are
reused where they already cover repo scouting, research provenance, Godot, UI,
and root-cause debugging. No home skill directory is mutated automatically.

Sources: [OpenAI skills catalog](https://github.com/openai/skills), [Agent Skills specification](https://openagentskills.dev/docs/specification), [skills.sh security guidance](https://www.skills.sh/docs).
