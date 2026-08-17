"""Terminal identity and semantic color. Stdlib only; respects NO_COLOR."""

from __future__ import annotations

import os
import sys
from typing import TextIO

PRODUCT = "AI HQ"
VERSION = "5.2"
IDENTITY = f"{PRODUCT} {VERSION}"
TAGLINE = "personal AI efficiency coach"
PROMISE = "HQ doesn't just help you use AI. It teaches you how to use AI better."
PIPELINE = "tool → skill → context → model → verification"

# Semantic roles. Color is extra; every state also has a glyph or word.
ROLE_OK = "ok"
ROLE_WARN = "warn"
ROLE_ERR = "err"
ROLE_INFO = "info"
ROLE_MUTED = "muted"
ROLE_ACCENT = "accent"
ROLE_TITLE = "title"

_ANSI = {
    ROLE_OK: "\033[32m",
    ROLE_WARN: "\033[33m",
    ROLE_ERR: "\033[31m",
    ROLE_INFO: "\033[36m",
    ROLE_MUTED: "\033[2m",
    ROLE_ACCENT: "\033[38;5;216m",
    ROLE_TITLE: "\033[1m",
}
_RESET = "\033[0m"
_BOLD = "\033[1m"


def color_enabled(*, stream: TextIO | None = None) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("AIHQ_COLOR", "").strip().lower() in {"0", "false", "no"}:
        return False
    if os.environ.get("AIHQ_COLOR", "").strip().lower() in {"1", "true", "yes"}:
        return True
    target = stream or sys.stdout
    return bool(getattr(target, "isatty", lambda: False)())


def paint(text: str, role: str, *, enabled: bool | None = None) -> str:
    if enabled is None:
        enabled = color_enabled()
    if not enabled:
        return text
    prefix = _ANSI.get(role, "")
    if not prefix:
        return text
    return f"{prefix}{text}{_RESET}"


def bold(text: str, *, enabled: bool | None = None) -> str:
    if enabled is None:
        enabled = color_enabled()
    if not enabled:
        return text
    return f"{_BOLD}{text}{_RESET}"


def glyph(role: str) -> str:
    return {
        ROLE_OK: "●",
        ROLE_WARN: "▲",
        ROLE_ERR: "■",
        ROLE_INFO: "◆",
        ROLE_MUTED: "○",
        ROLE_ACCENT: "◆",
    }.get(role, "·")


def basis_badge(basis: str | None) -> str:
    value = str(basis or "UNKNOWN").upper()
    if value in {"MEASURED", "PROVIDER", "ESTIMATED", "HEURISTIC", "UNKNOWN"}:
        return value
    return "UNKNOWN"
