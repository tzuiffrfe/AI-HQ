"""Extension contracts and local plugin discovery. No marketplace. No silent imports."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from aihq.paths import DATA, ROOT
from aihq.types import AIProvider, ModelDescriptor, NormalizedRequest, NormalizedResponse, ProviderHealth, TaskClass
from aihq.yamlutil import load_yaml_file

EXTENSIONS = ROOT / "extensions"
ENABLED_PATH = DATA / "plugins-enabled.json"
ALLOWED_CAPS = ("filesystem", "network", "shell", "credentials", "ui")


class SkillPlugin(Protocol):
    id: str

    def matches(self, task: TaskClass, user_text: str) -> bool:
        ...

    def policy_text(self) -> str:
        ...


class ToolPlugin(Protocol):
    id: str

    def can_handle(self, user_text: str) -> bool:
        ...

    def run(self, user_text: str) -> str:
        ...


class VerifierPlugin(Protocol):
    id: str

    def verify(self, text: str, user_text: str, task: TaskClass) -> dict[str, Any]:
        ...


class PricingSource(Protocol):
    def prices(self, provider: str, model: str) -> dict[str, float | None]:
        ...


class PolicyPlugin(Protocol):
    id: str

    def evaluate(self, facts: dict[str, Any]) -> list[dict[str, Any]]:
        ...


class ImporterPlugin(Protocol):
    id: str

    def ingest(self, path: str) -> dict[str, Any]:
        ...


class UICommandPlugin(Protocol):
    id: str

    def commands(self) -> list[tuple[str, str]]:
        ...


# Re-export provider contract so a contributor finds one module.
ProviderPlugin = AIProvider


@dataclass
class PluginManifest:
    id: str
    name: str
    kind: str
    description: str
    capabilities: list[str] = field(default_factory=list)
    filesystem: bool = False
    network: bool = False
    shell: bool = False
    credentials: list[str] = field(default_factory=list)
    entry: str | None = None
    source: str = ""
    bundled: bool = True
    enabled: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _enabled_ids() -> set[str]:
    if not ENABLED_PATH.exists():
        return set()
    try:
        payload = json.loads(ENABLED_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    rows = payload.get("enabled") if isinstance(payload, dict) else payload
    if isinstance(rows, list):
        return {str(item) for item in rows}
    return set()


def _save_enabled(ids: set[str]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    ENABLED_PATH.write_text(json.dumps({"enabled": sorted(ids)}, indent=2) + "\n", encoding="utf-8")


def _manifest_from_yaml(path: Path, enabled: set[str]) -> PluginManifest | None:
    try:
        payload = load_yaml_file(path)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    plugin_id = str(payload.get("id") or path.parent.name)
    caps = [str(item) for item in (payload.get("capabilities") or [])]
    return PluginManifest(
        id=plugin_id,
        name=str(payload.get("name") or plugin_id),
        kind=str(payload.get("kind") or "tool"),
        description=str(payload.get("description") or ""),
        capabilities=caps,
        filesystem=bool(payload.get("filesystem") or "filesystem" in caps),
        network=bool(payload.get("network") or "network" in caps),
        shell=bool(payload.get("shell") or "shell" in caps),
        credentials=[str(item) for item in (payload.get("credentials") or [])],
        entry=str(payload.get("entry") or "") or None,
        source=str(path),
        bundled=bool(payload.get("bundled", True)),
        enabled=plugin_id in enabled,
    )


def discover_plugins() -> list[PluginManifest]:
    enabled = _enabled_ids()
    rows: list[PluginManifest] = []
    seen: set[str] = set()
    if not EXTENSIONS.exists():
        return rows
    catalog = EXTENSIONS / "catalog.yaml"
    if catalog.exists():
        payload = load_yaml_file(catalog)
        for item in payload.get("plugins") or []:
            if not isinstance(item, dict):
                continue
            plugin_id = str(item.get("id") or "")
            if not plugin_id or plugin_id in seen:
                continue
            seen.add(plugin_id)
            caps = [str(c) for c in (item.get("capabilities") or [])]
            rows.append(
                PluginManifest(
                    id=plugin_id,
                    name=str(item.get("name") or plugin_id),
                    kind=str(item.get("kind") or "tool"),
                    description=str(item.get("description") or ""),
                    capabilities=caps,
                    filesystem=bool(item.get("filesystem") or "filesystem" in caps),
                    network=bool(item.get("network") or "network" in caps),
                    shell=bool(item.get("shell") or "shell" in caps),
                    credentials=[str(c) for c in (item.get("credentials") or [])],
                    entry=str(item.get("entry") or "") or None,
                    source=str(catalog),
                    bundled=bool(item.get("bundled", True)),
                    enabled=plugin_id in enabled,
                )
            )
    for path in sorted(EXTENSIONS.glob("*/plugin.yaml")):
        manifest = _manifest_from_yaml(path, enabled)
        if not manifest or manifest.id in seen:
            continue
        seen.add(manifest.id)
        rows.append(manifest)
    return rows


def format_plugins(rows: list[PluginManifest] | None = None) -> str:
    rows = rows if rows is not None else discover_plugins()
    lines = ["PLUGINS", "Local directory only. HQ does not import plugin Python until you enable and load it.", ""]
    installed = [row for row in rows if row.enabled]
    available = [row for row in rows if not row.enabled]
    lines.append("Installed")
    if installed:
        for row in installed:
            lines.append(f"✓ {row.name}  [{row.kind}]  {row.description}")
    else:
        lines.append("○ none enabled")
    lines.append("")
    lines.append("Available")
    if available:
        for row in available:
            perm = []
            if row.filesystem:
                perm.append("filesystem")
            if row.network:
                perm.append("network")
            if row.shell:
                perm.append("shell")
            if row.credentials:
                perm.append("credentials:" + ",".join(row.credentials))
            extra = f"  perms={','.join(perm)}" if perm else "  perms=none"
            lines.append(f"○ {row.name}  [{row.kind}]  {row.description}{extra}")
    else:
        lines.append("○ none")
    lines.extend(
        [
            "",
            "python -m aihq plugins show <id>",
            "python -m aihq plugins enable <id>",
            "python -m aihq plugins disable <id>",
        ]
    )
    return "\n".join(lines)


def format_plugin(plugin_id: str) -> str:
    rows = {row.id: row for row in discover_plugins()}
    row = rows.get(plugin_id)
    if not row:
        return f"Unknown plugin {plugin_id!r}. python -m aihq plugins"
    fs = "READ" if row.filesystem else "NONE"
    net = "YES" if row.network else "NONE"
    shell = "git read-only" if row.id == "git-tools" and row.shell else ("declared" if row.shell else "NONE")
    creds = ",".join(row.credentials) if row.credentials else "NONE"
    lines = [
        row.name,
        "",
        row.description or "(no description)",
        "",
        f"NAME           {row.name}",
        f"PURPOSE        {row.description or '-'}",
        f"CAPABILITIES   {', '.join(row.capabilities) or 'none'}",
        f"STATUS         {'enabled' if row.enabled else 'available (not enabled)'}",
        "",
        "PERMISSIONS",
        f"Filesystem: {fs}",
        f"Network:    {net}",
        f"Shell:      {shell}",
        f"Credentials:{creds}",
        "",
        f"id            {row.id}",
        f"kind          {row.kind}",
        f"entry         {row.entry or '(manifest only)'}",
        f"source        {row.source}",
        "",
        "Enable writes data/plugins-enabled.json. Python is imported only by",
        "`plugins load <id>` from files under extensions/. Not auto-enabled on create.",
    ]
    return "\n".join(lines)


def enable_plugin(plugin_id: str) -> dict[str, Any]:
    rows = {row.id: row for row in discover_plugins()}
    row = rows.get(plugin_id)
    if not row:
        return {"ok": False, "error": f"unknown plugin {plugin_id}"}
    ids = _enabled_ids()
    ids.add(plugin_id)
    _save_enabled(ids)
    return {"ok": True, "id": plugin_id, "enabled": True, "permissions": row.as_dict()}


def disable_plugin(plugin_id: str) -> dict[str, Any]:
    ids = _enabled_ids()
    ids.discard(plugin_id)
    _save_enabled(ids)
    return {"ok": True, "id": plugin_id, "enabled": False}


def _safe_plugin_file(entry: str) -> Path:
    module, _, cls_name = entry.partition(":")
    if not module or not cls_name or ".." in module or "/" in module or "\\" in module:
        raise ValueError("plugin entry must be module.path:ClassName under extensions/")
    if not all(part.isidentifier() for part in module.split(".")) or not cls_name.isidentifier():
        raise ValueError("plugin entry contains invalid identifiers")
    parts = module.split(".")
    path = EXTENSIONS.joinpath(*parts[:-1]) / f"{parts[-1]}.py"
    resolved = path.resolve()
    root = EXTENSIONS.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("plugin path escapes extensions/") from exc
    if not resolved.is_file():
        raise FileNotFoundError(str(resolved))
    return resolved


def load_plugin(plugin_id: str) -> dict[str, Any]:
    """Import one enabled plugin. Never called at TUI startup."""
    rows = {row.id: row for row in discover_plugins()}
    row = rows.get(plugin_id)
    if not row:
        return {"ok": False, "error": f"unknown plugin {plugin_id}"}
    if plugin_id not in _enabled_ids():
        return {"ok": False, "error": f"{plugin_id} is not enabled. python -m aihq plugins enable {plugin_id}"}
    if not row.entry:
        return {"ok": False, "error": "manifest has no entry; nothing to import"}
    try:
        path = _safe_plugin_file(row.entry)
    except (ValueError, FileNotFoundError) as exc:
        return {"ok": False, "error": str(exc)}
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"aihq_plugin_{plugin_id}", path)
    if spec is None or spec.loader is None:
        return {"ok": False, "error": "unable to load module spec"}
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls_name = row.entry.split(":", 1)[1]
    obj = getattr(module, cls_name, None)
    if obj is None:
        return {"ok": False, "error": f"{cls_name} not found in {path.name}"}
    instance = obj() if callable(obj) else obj
    return {"ok": True, "id": plugin_id, "object": instance, "path": str(path)}


def _slug(name: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "custom-plugin"


def create_plugin(name: str, *, destination: Path | None = None) -> dict[str, Any]:
    """Write a safe plugin skeleton. Does not enable it."""
    plugin_id = _slug(name).replace("-", "_")
    root = (destination or EXTENSIONS) / plugin_id
    if root.exists() and any(root.iterdir()):
        return {"ok": False, "error": f"{root} already exists", "id": plugin_id}
    root.mkdir(parents=True, exist_ok=True)
    class_name = "".join(part.capitalize() for part in plugin_id.split("_") if part) + "Tool"
    manifest = "\n".join(
        [
            f"id: {plugin_id}",
            f"name: {name.strip() or plugin_id}",
            "kind: tool",
            f"description: Local tool plugin ({plugin_id}). Safe skeleton — not enabled.",
            "capabilities: []",
            "filesystem: false",
            "network: false",
            "shell: false",
            "credentials: []",
            f"entry: {plugin_id}.tool:{class_name}",
            "bundled: false",
            "",
        ]
    )
    tool = f'''"""Safe ToolPlugin skeleton. No network. No credentials. Not enabled by default."""

from __future__ import annotations


class {class_name}:
    id = {plugin_id!r}

    def can_handle(self, user_text: str) -> bool:
        return user_text.strip().lower().startswith({plugin_id!r})

    def run(self, user_text: str) -> str:
        return f"{{self.id}} echo: {{user_text[:200]}}"
'''
    test = f'''from __future__ import annotations

import unittest
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parent / "tool.py"


class PluginSkeletonTests(unittest.TestCase):
    def test_echo(self) -> None:
        spec = importlib.util.spec_from_file_location("plugin_tool", _PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tool = module.{class_name}()
        self.assertTrue(tool.can_handle("{plugin_id} hello"))
        self.assertIn("{plugin_id}", tool.run("{plugin_id} hello"))


if __name__ == "__main__":
    unittest.main()
'''
    readme = f"""# {name.strip() or plugin_id}

Local AI HQ plugin skeleton. **Not enabled.**

```bash
python -m aihq plugins show {plugin_id}
python -m aihq plugins enable {plugin_id}
python -m aihq plugins load {plugin_id}
```

Permissions: filesystem NONE, network NONE, shell NONE, credentials NONE.
"""
    (root / "plugin.yaml").write_text(manifest, encoding="utf-8")
    (root / "tool.py").write_text(tool, encoding="utf-8")
    (root / f"test_{plugin_id}.py").write_text(test, encoding="utf-8")
    (root / "README.md").write_text(readme, encoding="utf-8")
    return {
        "ok": True,
        "id": plugin_id,
        "path": str(root),
        "enabled": False,
        "files": ["plugin.yaml", "tool.py", f"test_{plugin_id}.py", "README.md"],
    }


def format_created_plugin(payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
        return str(payload.get("error") or "plugin create failed")
    return "\n".join(
        [
            "PLUGIN CREATED  (not enabled)",
            f"id     {payload.get('id')}",
            f"path   {payload.get('path')}",
            "files  " + ", ".join(payload.get("files") or []),
            "",
            "HQ will not import this until you enable and load it.",
            f"python -m aihq plugins show {payload.get('id')}",
        ]
    )


__all__ = [
    "AIProvider",
    "ImporterPlugin",
    "ModelDescriptor",
    "NormalizedRequest",
    "NormalizedResponse",
    "PluginManifest",
    "PolicyPlugin",
    "PricingSource",
    "ProviderHealth",
    "ProviderPlugin",
    "SkillPlugin",
    "ToolPlugin",
    "UICommandPlugin",
    "VerifierPlugin",
    "create_plugin",
    "disable_plugin",
    "discover_plugins",
    "enable_plugin",
    "format_created_plugin",
    "format_plugin",
    "format_plugins",
    "load_plugin",
]
