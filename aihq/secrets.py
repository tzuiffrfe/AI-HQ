"""Never log or print secrets. Credentials live in env or OS stores, never in YAML."""

from __future__ import annotations

import os
import re
from typing import Any

SECRET_ENV_NAMES = (
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "VIBESTACK_OPENROUTER_API_KEY",
    "TOKENROUTER_API_KEY",
    "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "NVIDIA_API_KEY",
    "NVIDIA_NIM_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "DEEPSEEK_API_KEY",
    "DASHSCOPE_API_KEY",
    "QWEN_API_KEY",
    "UNSLOTH_API_KEY",
    "LOCAL_INFERENCE_KEY",
    "HUGGINGFACE_API_KEY",
)

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|authorization|bearer|token|secret|password)\s*[:=]\s*['\"]?([^\s'\"]+)"
)


def env_present(names: list[str]) -> bool:
    return any(bool(os.environ.get(name)) for name in names)


def first_env(names: list[str]) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


def redact(text: str) -> str:
    redacted = _SECRET_PATTERN.sub(r"\1: [REDACTED]", text)
    for name in SECRET_ENV_NAMES:
        value = os.environ.get(name)
        if value:
            redacted = redacted.replace(value, "[REDACTED]")
    return redacted


def redact_mapping(payload: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in payload.items():
        lowered = key.lower()
        if any(token in lowered for token in ("key", "token", "secret", "password", "authorization")):
            clean[key] = "[REDACTED]" if value else value
        elif isinstance(value, dict):
            clean[key] = redact_mapping(value)
        elif isinstance(value, str):
            clean[key] = redact(value)
        else:
            clean[key] = value
    return clean
