"""Minimal YAML subset loader (mappings, lists, scalars). No PyYAML dependency."""

from __future__ import annotations

from typing import Any


def load_yaml(text: str) -> Any:
    lines = text.replace("\t", "  ").splitlines()
    cleaned: list[str] = []
    for line in lines:
        stripped = line.split("#", 1)[0].rstrip()
        if stripped.strip():
            cleaned.append(stripped)
    if not cleaned:
        return {}
    value, _ = _parse_block(cleaned, 0, _indent(cleaned[0]))
    return value


def load_yaml_file(path) -> Any:
    return load_yaml(path.read_text(encoding="utf-8"))


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _parse_block(lines: list[str], index: int, indent: int) -> tuple[Any, int]:
    if index >= len(lines):
        return {}, index
    if lines[index].lstrip().startswith("- "):
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_map(lines: list[str], index: int, indent: int) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while index < len(lines):
        line = lines[index]
        current = _indent(line)
        if current < indent:
            break
        if current > indent:
            raise ValueError(f"Unexpected indent: {line}")
        if line.lstrip().startswith("- "):
            break
        key, _, rest = line.strip().partition(":")
        rest = rest.strip()
        index += 1
        if not rest:
            if index < len(lines) and _indent(lines[index]) > indent:
                value, index = _parse_block(lines, index, _indent(lines[index]))
            else:
                value = {}
        else:
            value = _parse_scalar(rest)
        result[key.strip()] = value
    return result, index


def _parse_list(lines: list[str], index: int, indent: int) -> tuple[list[Any], int]:
    result: list[Any] = []
    while index < len(lines):
        line = lines[index]
        current = _indent(line)
        if current < indent:
            break
        if not line.lstrip().startswith("- "):
            break
        item = line.strip()[2:]
        index += 1
        if item == "" or item.endswith(":") and ":" in item:
            if item.endswith(":") and item[:-1].strip() and " " not in item[:-1]:
                nested_key = item[:-1].strip()
                nested, index = _parse_block(lines, index, _indent(lines[index]) if index < len(lines) else indent + 2)
                result.append({nested_key: nested})
            else:
                nested, index = _parse_block(lines, index, _indent(lines[index]) if index < len(lines) else indent + 2)
                result.append(nested)
        elif ":" in item and not item.startswith(("'", '"')):
            key, _, rest = item.partition(":")
            mapping = {key.strip(): _parse_scalar(rest.strip())}
            if index < len(lines) and _indent(lines[index]) > current:
                extra, index = _parse_map(lines, index, _indent(lines[index]))
                mapping.update(extra)
            result.append(mapping)
        else:
            result.append(_parse_scalar(item))
    return result, index


def _parse_scalar(raw: str) -> Any:
    if raw in {"", "null", "Null", "~"}:
        return None
    if raw in {"[]"}:
        return []
    if raw in {"{}"}:
        return {}
    if raw in {"true", "True"}:
        return True
    if raw in {"false", "False"}:
        return False
    if (raw.startswith("'") and raw.endswith("'")) or (raw.startswith('"') and raw.endswith('"')):
        return raw[1:-1]
    try:
        if "." in raw:
            return float(raw)
        return int(raw)
    except ValueError:
        return raw
