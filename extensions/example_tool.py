"""Example ToolPlugin. Copy this pattern; do not register stubs in production."""

from __future__ import annotations


class ExampleUppercaseTool:
    id = "example-uppercase"

    def can_handle(self, user_text: str) -> bool:
        return user_text.lower().startswith("uppercase:")

    def run(self, user_text: str) -> str:
        _, _, rest = user_text.partition(":")
        return rest.strip().upper()
