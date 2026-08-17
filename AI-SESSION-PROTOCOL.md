# AI Session Protocol

This is the canonical lifecycle. `AI-TOOL-ROUTING.md` maps the lifecycle to Cursor, Codex, and ChatGPT.

## 1. Start

1. Resolve the instruction hierarchy: universal policy, tool adapter, project guidance, relevant skill, task brief, and handoff.
2. Read `git status` and project guidance.
3. Find the owning symbol, source of truth, nearby implementation, tests, and normal commands.
4. Exclude generated output, dependencies, caches, binaries, and unrelated history.

Do not dump a repository tree or attach a whole folder by habit.

## 2. Normalize the task

Use the smallest useful brief:

- **Goal:** the behavior to change.
- **Constraints:** boundaries, compatibility, safety, or non-goals.
- **Acceptance:** observable evidence that proves completion.

Infer obvious acceptance checks. Ask only when a missing decision blocks safe work.

## 3. Choose scope and route

Use the cheapest route that fits uncertainty, coupling, and risk. Do not escalate because a task sounds important or long. Use a relevant specialist skill only when it adds non-trivial workflow value. Do not load unrelated skills.

## 4. Implement

Search before invention. Reuse existing dependencies and patterns. Change the smallest complete surface. Preserve project conventions and invariants. Do not broaden scope after acceptance is clear.

## 5. Validate

Run the cheapest sufficient check first: local/static check, targeted reproduction or test, related tests, then typecheck/lint/build. Run the full suite only when coupling, a milestone, or the acceptance gate requires it. Reuse valid unchanged evidence.

If a check fails, classify the failure before retrying. Change the evidence, hypothesis, location, or route. Never repeat an expensive attempt unchanged.

## 6. Review

Inspect the real diff. Check acceptance, scope, architecture fit, duplicate code, temporary artifacts, filler comments, debug output, and unverified claims. Remove avoidable slop.

## 7. Handoff and resume

Write a handoff only when work is unfinished or another session must continue. Keep only goal, current state, completed work, relevant files, verified results, blocker, and next action. Delete or archive stale handoff state after completion.

Start a new chat when the goal, subsystem, research phase, or useful context changes. Resume by reading project guidance, `git status`, and the named handoff files.

## 8. Stop

Stop when acceptance is true, validation is sufficient, and the diff is clean. Report changed files, checks run, material uncertainty, and required user action. Do not add “while I was here” work.
