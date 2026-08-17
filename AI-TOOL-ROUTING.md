# AI Tool Routing

Canonical lifecycle: `AI-SESSION-PROTOCOL.md`.

## Difficulty route

| Level | Evidence | Route |
|---|---|---|
| L0 completion | obvious local continuation or one-line edit | Cursor Tab |
| L1 narrow | known file and small behavior change | Cursor Inline / `/build` Auto |
| L2 normal | several related files or unknown location | `/scout` Auto, then `/build` Auto |
| L3 hard | coupled behavior, subtle debugging, calibration, security, or two changed-hypothesis failures | Codex GPT-5.6 Terra Medium; Sol Medium remains the faster fallback |
| L4 long | large bounded implementation, audit, migration, benchmark, or system task | Codex GPT-5.6 Terra Medium |

Route by uncertainty, coupling, and risk. Do not escalate by word count or importance. Do not retry an unchanged hypothesis.

## Routes

| Need | Primary | Context | First validation |
|---|---|---|---|
| Tiny completion | Cursor Tab | current line or symbol | visual or syntax check |
| Known narrow edit | Cursor Inline / Ctrl+K | selected lines or file | local check |
| Reconnaissance | Cursor `/scout` | symbols, search, small ranges | evidence list |
| Normal implementation | Cursor `/build` | affected files and tests | targeted test/check |
| Difficult engineering | Cursor `/deep` | coupled subsystem only | reproduction plus regression |
| Long autonomous work | Codex CLI | project docs, handoff, named files | targeted then boundary checks |
| Current external research | ChatGPT or Codex `research` | primary sources and decision context | source/date/confidence record |

## Codex profiles

- `standard`: normal implementation stays in Cursor; explicit Codex fallback is Sol Medium.
- `quick`: obvious low-risk maintenance; Cursor Tab/Inline; no web search.
- `release`: read-only milestone review; no higher-effort model is justified by current evidence.
- `deep`: difficult repository work; Codex Terra Medium; Sol Medium is the lower-usage fallback.
- `readonly` / `research`: evidence gathering without source edits.

Use explicit flags when the profile is not enough: `-a on-request -s workspace-write`. Use `-s danger-full-access` only for a bounded, approved system action.

The user-owned Codex base config currently names Sol with High effort. That file was not changed in this workspace; invoke the explicit model/effort above because the real battery did not justify routine High effort.

## Session choices

- New goal: start a fresh chat.
- Resume: read project guidance, `git status`, and the compact handoff.
- Skill: invoke only the matching specialist. A simple rename needs none.
- Failure: classify the cause, collect new evidence, then change route or hypothesis.
- Done: diff, sufficient validation, concise report, stop.

## Tool roles

Cursor is the fast interactive surface. Codex is the autonomous CLI surface. ChatGPT is the research and strategy surface. PowerShell, Git, Node/npm, Python, and Godot are project tools, not AI routes.

HQ chat (`python -m aihq chat`) is a separate inference OS. Daily coding in this repo still follows the table above; do not route Cursor sessions through Qwen/Glimmer unless the user asked HQ to run the task.
