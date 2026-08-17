"""Local fleet status ToolPlugin. Reads last-known files. Does not start servers."""

from __future__ import annotations

from aihq.local_setup import format_fleet


class OllamaStatusTool:
    id = "ollama-status"

    def can_handle(self, user_text: str) -> bool:
        lowered = user_text.lower()
        return "ollama" in lowered or "local model" in lowered or "local fleet" in lowered

    def run(self, user_text: str) -> str:
        _ = user_text
        return format_fleet()
