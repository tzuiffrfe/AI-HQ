"""Read-only git ToolPlugin. Never commits. Shell is git metadata only."""

from __future__ import annotations

from aihq.gitctx import format_snapshot, snapshot


class GitStatusTool:
    id = "git-tools"

    def can_handle(self, user_text: str) -> bool:
        lowered = user_text.lower().strip()
        return lowered in {"git", "git status", "git branch", "git log"} or lowered.startswith("git status")

    def run(self, user_text: str) -> str:
        _ = user_text
        payload = snapshot()
        payload["note"] = "Read-only git inspection. HQ never commits from this plugin."
        return format_snapshot(payload) + "\n" + str(payload["note"])
