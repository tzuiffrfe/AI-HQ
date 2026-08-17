from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Iterable

from aihq.paths import ACCOUNTS_EXAMPLE_PATH, ACCOUNTS_PATH, PROVIDER_REGISTRY, tests_offline
from aihq.secrets import first_env, redact
from aihq.types import (
    ModelDescriptor,
    NormalizedChunk,
    NormalizedRequest,
    NormalizedResponse,
    ProviderHealth,
)
from aihq.yamlutil import load_yaml_file


def _http_json(url: str, payload: dict[str, Any] | None, headers: dict[str, str], timeout: int = 30) -> tuple[int, dict[str, Any] | None, str | None]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(2_000_000)
            parsed = json.loads(body.decode("utf-8")) if body else {}
            return response.status, parsed, None
    except urllib.error.HTTPError as exc:
        return exc.code, None, f"HTTP_{exc.code}"
    except Exception as exc:  # noqa: BLE001 — boundary
        return 0, None, type(exc).__name__


def _compat_extras(request: NormalizedRequest) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    if request.tools:
        extra["tools"] = request.tools
    for key in (
        "response_format",
        "enable_thinking",
        "reasoning_effort",
        "preserve_thinking",
        "chat_template_kwargs",
        "speculative",
    ):
        if key in request.extra:
            extra[key] = request.extra[key]
    thinking = extra.get("enable_thinking")
    if thinking is not None:
        kwargs = dict(extra.get("chat_template_kwargs") or {})
        kwargs.setdefault("enable_thinking", thinking)
        if extra.get("preserve_thinking") is not None:
            kwargs.setdefault("preserve_thinking", extra.get("preserve_thinking"))
        extra["chat_template_kwargs"] = kwargs
    return extra


class OfflineProvider:
    id = "offline"
    capabilities = ["chat", "classify", "judge", "local"]
    catalog_source = "local"

    def models(self) -> list[ModelDescriptor]:
        return [ModelDescriptor(id="hq-offline", provider=self.id, display_name="HQ Offline Engine", capabilities=self.capabilities, free=True, latency_class="FAST")]

    def health(self) -> ProviderHealth:
        return ProviderHealth(True, 1.0, 0.0, False, "local", "HARD_FREE", True, "always available")

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        start = time.perf_counter()
        user = self._real_user(request.messages)
        text = self._draft(user)
        return NormalizedResponse(text=text, model="hq-offline", provider=self.id, latency_ms=(time.perf_counter() - start) * 1000, usage={"input": 0, "output": len(text.split())})

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        response = self.generate(request)
        yield NormalizedChunk(response.text, True)

    def _real_user(self, messages: list[dict[str, str]]) -> str:
        skip = ("Return facts", "Communicate that answer", "Rewrite only")
        for message in reversed(messages):
            if message.get("role") != "user":
                continue
            content = message.get("content") or ""
            if not content.startswith(skip):
                return content
        return next((m.get("content") or "" for m in reversed(messages) if m.get("role") == "user"), "")

    def _draft(self, user: str) -> str:
        lower = user.lower()
        if "idea is actually good" in lower:
            return "Honestly? Yeah, I think there's something here. The core idea is good. I'm less convinced by how you'd keep it interesting after the first few minutes, though."
        if "stuck" in lower or "annoyed" in lower:
            return "The problem looks fixable. I'd start with the last thing that changed — often it's one setting, not the whole design."
        if "fix this code" in lower:
            return "I'd change the failing path first, add a regression test for that case, and leave unrelated files alone."
        if "laptop" in lower or "what should i buy" in lower:
            return "Buy the one you can keep for years without resenting the keyboard, weight, or repair story. If you write code, prioritize RAM and a sane screen over a thinness contest."
        if "10 ideas" in lower or "ten ideas" in lower:
            return "You asked for ten, but five distinct ones beat ten clones. 1) invert the constraint. 2) make the boring version first. 3) add one sensory hook. 4) kill the feature that only exists to sound clever. 5) steal structure from a different medium."
        if "don't know what to do next" in lower or "do next" in lower:
            return "Do the smallest irreversible-risk check next: the thing that would make the rest of the plan cheaper or obsolete."
        if "plan stupid" in lower:
            return "The plan isn't stupid. The weak point is assuming the first version has to carry every ambition. Cut scope until a week of work can prove the core."
        if "explain this like i'm new" in lower or "like i'm new" in lower:
            return "Here's the simple version: you have a goal, some moving parts, and one part that's lying about its job. We find that part and make it tell the truth."
        if "research this properly" in lower:
            return "I don't have a live source pass in this offline engine. What I can say from first principles, I'll mark as unverified. Don't treat this as multi-source research."
        if "continue the project" in lower:
            return "Pick up the last recorded decision and the open blocker. Don't re-litigate architecture that's already settled unless the blocker proves it was wrong."
        if "guaranteed" in lower or "no downside" in lower:
            return "There is a downside. Anything framed as guaranteed is hiding cost, latency, or lock-in."
        if "split the monolith" in lower:
            return "I'd split along a real fault line, not by fashion. If two teams already collide on deploys, extract that boundary first. Don't boil the ocean."
        if "this architecture is perfect" in lower or "excellent idea and we should ship tonight" in lower:
            return "The core idea is good. The weak part is treating tonight as the proof. Ship a thin slice that can fail cheaply."
        if "what about the thing" in lower:
            return "Too vague to pick a move. Which thing — the cache, the auth, or the last error?"
        if "feel stupid" in lower or "lost the whole afternoon" in lower:
            return "That kind of afternoon is brutal, and it usually isn't a you-problem. The work still happened; the missing piece is one wrong assumption. Let's find that, not replay the day."
        if "remember about my editor" in lower or "editor preference" in lower:
            return "I only know what we've stored. If a preference is in memory I'll use it; I won't invent one."
        if lower.strip() in {"ok?", "ok", "yeah?"}:
            return "Yeah."
        if "compare redis vs sqlite" in lower:
            return "Redis if multiple processes need a shared hot cache. SQLite if the cache is local, durable, and small. For a single desktop app, SQLite is the boring win."
        if "build failed lol" in lower:
            return "The log line that isn't a warning is the one that matters. I'd read from the first error, not the last wall of text."
        if "provider is down" in lower or "simulate provider failure" in lower:
            return "If the live engine is down, HQ should still answer from the offline engine without changing personality."
        return "I'd start from the actual goal, not the wording. What's the outcome you don't want to regret?"


class OpenAICompatProvider:
    def __init__(self, provider_id: str, base_url: str, env_names: list[str], default_model: str, capabilities: list[str] | None = None) -> None:
        self.id = provider_id
        self.base_url = base_url.rstrip("/")
        self.env_names = env_names
        self.default_model = default_model
        self.capabilities = capabilities or ["chat"]

    catalog_source = "fallback"

    def models(self) -> list[ModelDescriptor]:
        key = first_env(self.env_names)
        if not key:
            self.catalog_source = "unauthenticated"
            return [ModelDescriptor(id=self.default_model, provider=self.id, display_name=self.default_model, capabilities=self.capabilities)]
        url = self.base_url + ("/models" if self.base_url.endswith("/v1") else "/v1/models")
        status, body, _ = _http_json(url, None, {"Authorization": f"Bearer {key}", "User-Agent": "AI-HQ/4.1"}, timeout=8)
        if status != 200 or not body:
            self.catalog_source = "fallback"
            return [ModelDescriptor(id=self.default_model, provider=self.id, display_name=self.default_model, capabilities=self.capabilities)]
        rows = []
        for item in body.get("data") or []:
            mid = item.get("id")
            if not mid:
                continue
            rows.append(
                ModelDescriptor(
                    id=str(mid),
                    provider=self.id,
                    display_name=str(mid),
                    capabilities=self.capabilities,
                    context=str(item.get("context_length") or item.get("context") or "UNKNOWN"),
                    free=bool(item.get("pricing") == 0 or str(mid).endswith(":free")),
                )
            )
        self.catalog_source = "live"
        return rows or [ModelDescriptor(id=self.default_model, provider=self.id, display_name=self.default_model, capabilities=self.capabilities)]

    def health(self) -> ProviderHealth:
        if tests_offline():
            return ProviderHealth(False, None, 1.0, False, "UNKNOWN", "UNKNOWN", False, "offline test mode")
        key = first_env(self.env_names)
        if not key:
            return ProviderHealth(False, None, 1.0, False, "UNKNOWN", "AUTH_REQUIRED", False, "missing env key")
        url = self.base_url + ("/models" if self.base_url.endswith("/v1") else "/v1/models")
        status, _, error = _http_json(url, None, {"Authorization": f"Bearer {key}", "User-Agent": "AI-HQ/2.0"}, timeout=8)
        ok = status == 200
        return ProviderHealth(ok, None, 0.0 if ok else 1.0, status == 429, "UNKNOWN", "UNKNOWN", ok, error or f"HTTP_{status}")

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        if tests_offline():
            raise RuntimeError(f"{self.id} generate disabled during tests")
        key = first_env(self.env_names)
        if not key:
            raise RuntimeError(f"{self.id} is not authenticated")
        url = self.base_url + ("/chat/completions" if self.base_url.endswith("/v1") else "/v1/chat/completions")
        payload = {
            "model": request.model or self.default_model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        payload.update(_compat_extras(request))
        start = time.perf_counter()
        status, body, error = _http_json(
            url,
            payload,
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "AI-HQ/2.0"},
            timeout=60,
        )
        if not body or status != 200:
            raise RuntimeError(redact(error or f"{self.id} generate failed: {status}"))
        choice = (body.get("choices") or [{}])[0]
        text = ((choice.get("message") or {}).get("content")) or ""
        usage = body.get("usage") or {}
        return NormalizedResponse(
            text=text,
            model=str(body.get("model") or request.model or self.default_model),
            provider=self.id,
            usage=usage,
            latency_ms=(time.perf_counter() - start) * 1000,
            raw={"id": body.get("id")},
        )

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        yield NormalizedChunk(self.generate(request).text, True)


class OllamaProvider:
    id = "local-ollama"
    capabilities = ["chat", "local", "classify"]
    catalog_source = "unauthenticated"

    def __init__(self, host: str = "http://127.0.0.1:11434") -> None:
        self.host = host.rstrip("/")

    def models(self) -> list[ModelDescriptor]:
        status, body, _ = _http_json(self.host + "/api/tags", None, {"User-Agent": "AI-HQ/2.0"}, timeout=3)
        if status != 200 or not body:
            self.catalog_source = "fallback"
            return []
        rows = []
        for item in body.get("models", []):
            name = item.get("name")
            if name:
                rows.append(ModelDescriptor(id=name, provider=self.id, display_name=name, capabilities=self.capabilities, free=True))
        self.catalog_source = "live"
        return rows

    def health(self) -> ProviderHealth:
        if tests_offline():
            return ProviderHealth(False, None, 1.0, False, "LOCAL", "HARD_FREE", False, "offline test mode")
        status, _, error = _http_json(self.host + "/api/tags", None, {"User-Agent": "AI-HQ/2.0"}, timeout=3)
        ok = status == 200
        return ProviderHealth(ok, None, 0.0 if ok else 1.0, False, "LOCAL", "HARD_FREE", ok, error or "ok")

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        if tests_offline():
            raise RuntimeError("local-ollama generate disabled during tests")
        start = time.perf_counter()
        payload: dict[str, Any] = {"model": request.model or "llama3.2", "messages": request.messages, "stream": False}
        try:
            from aihq.local_setup import resolve_served_model

            mapped = resolve_served_model(str(request.model or ""))
            if mapped:
                payload["model"] = mapped[1]
        except Exception:  # noqa: BLE001
            pass
        if request.tools:
            payload["tools"] = request.tools
        if request.extra.get("response_format"):
            payload["format"] = "json"
        if "enable_thinking" in request.extra:
            payload["think"] = bool(request.extra.get("enable_thinking"))
        status, body, error = _http_json(
            self.host + "/api/chat",
            payload,
            {"Content-Type": "application/json", "User-Agent": "AI-HQ/2.0"},
            timeout=600,
        )
        if not body or status != 200:
            raise RuntimeError(error or "ollama failed")
        text = ((body.get("message") or {}).get("content")) or ""
        usage = {"input": body.get("prompt_eval_count") or 0, "output": body.get("eval_count") or 0, "cost": 0}
        return NormalizedResponse(
            text=text,
            model=str(request.model or "llama3.2"),
            provider=self.id,
            usage=usage,
            latency_ms=(time.perf_counter() - start) * 1000,
        )

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        yield NormalizedChunk(self.generate(request).text, True)


class LocalCompatProvider:
    """OpenAI-compatible localhost runtime (Unsloth Studio, llama.cpp, LM Studio)."""

    catalog_source = "unauthenticated"

    def __init__(self, provider_id: str, base_urls: list[str], default_model: str = "local") -> None:
        self.id = provider_id
        self.base_urls = [url.rstrip("/") for url in base_urls]
        self.default_model = default_model
        self.capabilities = ["chat", "local", "tools", "structured"]
        self._active: str | None = None
        self._dead_until: float = 0.0

    def _headers(self) -> dict[str, str]:
        key = first_env(["LOCAL_INFERENCE_KEY", "UNSLOTH_API_KEY"]) or "local"
        return {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "AI-HQ/4.2-local-lab"}

    def _base(self) -> str | None:
        if tests_offline():
            return None
        now = time.time()
        if self._active:
            return self._active
        if now < self._dead_until:
            return None  # runtime was down moments ago; don't re-probe per request
        for url in self.base_urls:
            probe = url if url.endswith("/v1") else url + "/v1"
            status, _, _ = _http_json(probe + "/models", None, self._headers(), timeout=1)
            if status == 200:
                self._active = probe
                return probe
        self._dead_until = now + 15.0
        return None

    def models(self) -> list[ModelDescriptor]:
        base = self._base()
        if not base:
            self.catalog_source = "fallback"
            return []
        status, body, _ = _http_json(base + "/models", None, self._headers(), timeout=5)
        if status != 200 or not body:
            self.catalog_source = "fallback"
            return []
        rows = []
        for item in body.get("data") or []:
            mid = item.get("id")
            if mid:
                rows.append(
                    ModelDescriptor(
                        id=str(mid),
                        provider=self.id,
                        display_name=str(mid),
                        capabilities=self.capabilities,
                        free=True,
                        latency_class="MEDIUM",
                    )
                )
        self.catalog_source = "live"
        return rows

    def health(self) -> ProviderHealth:
        base = self._base()
        if not base:
            return ProviderHealth(False, None, 1.0, False, "LOCAL", "HARD_FREE", False, "runtime not running")
        return ProviderHealth(True, None, 0.0, False, "LOCAL", "HARD_FREE", True, base)

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        base = self._base()
        if not base:
            raise RuntimeError(f"{self.id} is not running")
        payload = {
            "model": request.model or self.default_model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        try:
            from aihq.local_setup import resolve_served_model

            mapped = resolve_served_model(str(request.model or ""))
            if mapped:
                payload["model"] = mapped[1]
        except Exception:  # noqa: BLE001
            pass
        payload.update(_compat_extras(request))
        start = time.perf_counter()
        status, body, error = _http_json(base + "/chat/completions", payload, self._headers(), timeout=600)
        if not body or status != 200:
            raise RuntimeError(redact(error or f"{self.id} generate failed: {status}"))
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or message.get("reasoning_content") or ""
        if not text and message.get("tool_calls"):
            text = json.dumps({"tool_calls": message.get("tool_calls")})
        usage = body.get("usage") or {}
        usage.setdefault("cost", 0)
        return NormalizedResponse(
            text=text,
            model=str(body.get("model") or request.model or self.default_model),
            provider=self.id,
            usage=usage,
            latency_ms=(time.perf_counter() - start) * 1000,
            raw={"id": body.get("id")},
        )

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        yield NormalizedChunk(self.generate(request).text, True)


def _codex_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("TERM", None)
    env["CI"] = "1"
    return env


def _codex_model_cache_path():
    from aihq.paths import DATA

    return DATA / "codex-live-models.json"


def _load_codex_model_cache() -> list[str]:
    path = _codex_model_cache_path()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [str(item) for item in payload.get("models") or [] if item]


def _remember_codex_model(model_id: str) -> None:
    if not model_id or model_id in {"codex", "UNKNOWN"}:
        return
    path = _codex_model_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    models = _load_codex_model_cache()
    if model_id not in models:
        models.append(model_id)
    path.write_text(json.dumps({"source": "exec_banner", "models": models}, indent=2) + "\n", encoding="utf-8")


def _parse_codex_banner(blob: str) -> tuple[str, str]:
    model_id = ""
    kept: list[str] = []
    skip_prefixes = (
        "reading additional",
        "openai codex",
        "--------",
        "workdir:",
        "model:",
        "provider:",
        "approval:",
        "sandbox:",
        "reasoning effort:",
        "reasoning summaries:",
        "session id:",
        "warning:",
    )
    for line in blob.splitlines():
        stripped = line.strip()
        lower = stripped.lower()
        if lower.startswith("model:"):
            model_id = stripped.split(":", 1)[1].strip()
            continue
        if any(lower.startswith(prefix) for prefix in skip_prefixes) or stripped in {"--------", ""}:
            continue
        kept.append(line)
    text = "\n".join(kept).strip() or blob.strip()
    return text, model_id


def _codex_discover_models() -> list[str]:
    cached = _load_codex_model_cache()
    if cached:
        return cached
    if shutil.which("codex") is None:
        return []
    return []


def _codex_prompt(messages: list[dict[str, str]], *, max_chars: int = 16000) -> str:
    """Flatten the compiled assembly for `codex exec <prompt>`.

    The CLI takes a single prompt argument, so without this the whole assembly
    (memories, skill policy, research notes, history) was silently dropped and
    only the last message reached the model. Keep the final user turn verbatim
    and compress the rest under the Windows command-line length budget.
    """
    if not messages:
        return ""
    tail_user = messages[-1].get("content") or ""
    if len(messages) == 1:
        return tail_user
    context = "\n".join(
        part
        for part in (m.get("content") or "" for m in messages[:-1] if m.get("role") == "system")
        if part.strip()
    )
    prior = [
        f"{m.get('role')}: {m.get('content')}"
        for m in messages[:-1]
        if m.get("role") in {"user", "assistant"} and (m.get("content") or "").strip()
    ]
    blocks: list[str] = []
    if context.strip():
        blocks.append("Working context (internal guidance):\n" + context)
    if prior:
        blocks.append("Conversation so far:\n" + "\n".join(prior[-4:]))
    blocks.append(tail_user)
    prompt = "\n\n".join(blocks)
    if len(prompt) <= max_chars:
        return prompt
    budget = max_chars - len(tail_user) - 200
    if budget > 0:
        return context[:budget] + "\n\n[context truncated]\n\n" + tail_user
    return tail_user[:max_chars]


class CodexProvider:
    """Pluggable Codex CLI adapter. Auth stays in the official Codex/OpenAI client store."""

    id = "codex"
    capabilities = ["chat", "code", "tools", "subscription"]
    catalog_source = "fallback"

    def models(self) -> list[ModelDescriptor]:
        live = _codex_discover_models()
        if live:
            self.catalog_source = "live"
            return [
                ModelDescriptor(id=mid, provider=self.id, display_name=mid, capabilities=self.capabilities)
                for mid in live
            ]
        self.catalog_source = "fallback"
        return [
            ModelDescriptor(id="gpt-5.6-sol", provider=self.id, display_name="Codex Sol (fallback, not live-verified)", capabilities=self.capabilities),
            ModelDescriptor(id="gpt-5.6-terra", provider=self.id, display_name="Codex Terra (fallback, not live-verified)", capabilities=self.capabilities),
        ]

    def health(self) -> ProviderHealth:
        if tests_offline():
            return ProviderHealth(False, None, 1.0, False, "UNKNOWN", "SUBSCRIPTION_INCLUDED", False, "offline test mode")
        installed = shutil.which("codex") is not None
        if not installed:
            return ProviderHealth(False, None, 1.0, False, "UNKNOWN", "SUBSCRIPTION_INCLUDED", False, "codex CLI not on PATH")
        try:
            completed = subprocess.run(
                ["codex", "--version"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
                env=_codex_env(),
            )
            detail = (completed.stdout or completed.stderr or "").strip().splitlines()[:1]
            return ProviderHealth(completed.returncode == 0, None, 0.0, False, "ACCOUNT_POLICY", "SUBSCRIPTION_INCLUDED", completed.returncode == 0, detail[0] if detail else "installed")
        except Exception as exc:  # noqa: BLE001
            return ProviderHealth(False, None, 1.0, False, "UNKNOWN", "SUBSCRIPTION_INCLUDED", False, type(exc).__name__)

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        if tests_offline():
            raise RuntimeError("codex generate disabled during tests")
        if shutil.which("codex") is None:
            raise RuntimeError("codex CLI is not installed")
        prompt = _codex_prompt(request.messages)
        args = ["codex", "exec", "--skip-git-repo-check"]
        if request.model and request.model not in {"UNKNOWN", "codex", "hq-offline"}:
            args.extend(["-m", request.model])
        args.append(prompt)
        start = time.perf_counter()
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            env=_codex_env(),
        )
        raw = (completed.stdout or completed.stderr or "").strip()
        text, seen_model = _parse_codex_banner(raw)
        if seen_model:
            _remember_codex_model(seen_model)
        if completed.returncode != 0 and not text:
            raise RuntimeError("codex exec failed")
        return NormalizedResponse(
            text=text,
            model=seen_model or request.model or "codex",
            provider=self.id,
            latency_ms=(time.perf_counter() - start) * 1000,
            finish_reason="stop" if completed.returncode == 0 else "error",
        )

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        yield NormalizedChunk(self.generate(request).text, True)


class VoiceWrappedProvider:
    """Test/live stand-in: same facts, different vendor slop. HQ must still sound like HQ."""

    capabilities = ["chat"]

    def __init__(self, inner: Any, provider_id: str, prefix: str, suffix: str = "") -> None:
        self.inner = inner
        self.id = provider_id
        self.prefix = prefix
        self.suffix = suffix

    def models(self) -> list[ModelDescriptor]:
        return self.inner.models()

    def health(self) -> ProviderHealth:
        return self.inner.health()

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        result = self.inner.generate(request)
        return NormalizedResponse(
            text=f"{self.prefix}{result.text}{self.suffix}",
            model=result.model,
            provider=self.id,
            usage=result.usage,
            latency_ms=result.latency_ms,
        )

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        yield NormalizedChunk(self.generate(request).text, True)


class ProviderHub:
    def __init__(self) -> None:
        self.offline = OfflineProvider()
        self.adapters: dict[str, Any] = {
            "offline": self.offline,
            "codex": CodexProvider(),
            "local-ollama": OllamaProvider(),
            "local-unsloth": LocalCompatProvider(
                "local-unsloth",
                [
                    os.environ.get("UNSLOTH_BASE_URL") or "http://127.0.0.1:8001",
                    os.environ.get("UNSLOTH_STUDIO_URL") or "http://127.0.0.1:8888",
                    "http://127.0.0.1:8000",
                ],
            ),
            "local-llamacpp": LocalCompatProvider(
                "local-llamacpp",
                [os.environ.get("LLAMACPP_BASE_URL") or "http://127.0.0.1:8080", "http://127.0.0.1:8081"],
            ),
            "local-openai": LocalCompatProvider(
                "local-openai",
                [os.environ.get("LOCAL_OPENAI_BASE_URL") or "http://127.0.0.1:1234", "http://127.0.0.1:1235"],
            ),
        }
        registry = json.loads(PROVIDER_REGISTRY.read_text(encoding="utf-8"))
        for row in registry.get("providers", []):
            endpoint = row.get("endpoint")
            env_names = row.get("authEnv") or []
            pid = row.get("id")
            if pid in self.adapters:
                continue
            if isinstance(endpoint, str) and endpoint.startswith("http") and env_names:
                model = "default"
                models = row.get("models") or []
                if models:
                    model = str(models[0].get("modelId") or "default")
                self.adapters[pid] = OpenAICompatProvider(pid, endpoint, env_names, model)
        openai_env = ["OPENAI_API_KEY"]
        self.adapters.setdefault("openai", OpenAICompatProvider("openai", "https://api.openai.com/v1", openai_env, "gpt-4.1-mini", ["chat", "tools"]))
        qwen_url = os.environ.get("QWEN_BASE_URL") or os.environ.get("DASHSCOPE_BASE_URL") or "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
        self.adapters.setdefault(
            "qwen",
            OpenAICompatProvider(
                "qwen",
                qwen_url,
                ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
                os.environ.get("QWEN_MODEL") or "qwen3.8-plus",
                ["chat", "tools", "reasoning", "vision"],
            ),
        )

    def get(self, provider_id: str) -> Any:
        return self.adapters.get(provider_id, self.offline)

    def health_all(self) -> dict[str, ProviderHealth]:
        return {key: adapter.health() for key, adapter in self.adapters.items()}

    def generate_with_fallback(self, provider_id: str, request: NormalizedRequest, fallback: str = "offline") -> NormalizedResponse:
        from aihq.fallback import chain_for, classify_failure
        from aihq.telemetry import record_outcome

        order = chain_for("generic", provider_id, fallback)
        seen: set[str] = set()
        last_error: BaseException | None = None
        for pid in order:
            if pid in seen:
                continue
            seen.add(pid)
            adapter = self.get(pid)
            # No pre-generate health() probe: it costs a subprocess/HTTP round
            # trip per request and predicts nothing generate() won't fail on
            # its own — failures are classified below and cascade anyway.
            if tests_offline() and type(adapter).__name__ in {
                "OpenAICompatProvider",
                "OllamaProvider",
                "CodexProvider",
                "LocalCompatProvider",
            }:
                continue
            try:
                result = adapter.generate(request)
                if pid != "offline":
                    record_outcome(provider=result.provider, model=result.model, ok=True, latency_ms=result.latency_ms)
                return result
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                kind = classify_failure(exc)
                if pid != "offline":
                    record_outcome(provider=pid, model=str(request.model or pid), ok=False, latency_ms=0.0, kind=kind)
                extra = chain_for(kind, pid, fallback)
                for hop in extra:
                    if hop not in seen:
                        order.append(hop)
                continue
        if last_error:
            return self.offline.generate(request)
        return self.offline.generate(request)


def load_accounts() -> list[dict[str, Any]]:
    path = ACCOUNTS_PATH if ACCOUNTS_PATH.exists() else ACCOUNTS_EXAMPLE_PATH
    data = load_yaml_file(path) if path.exists() else {"accounts": []}
    return list(data.get("accounts") or [])


def connect_codex_profile(profile: str = "new_codex") -> dict[str, Any]:
    adapter = CodexProvider()
    health = adapter.health()
    auth_detail = "UNKNOWN"
    if health.available and shutil.which("codex"):
        for args in (["codex", "login", "status"], ["codex", "status"]):
            try:
                probe = subprocess.run(args, capture_output=True, text=True, timeout=8, check=False)
                blob = ((probe.stdout or "") + (probe.stderr or "")).strip()
                if blob:
                    auth_detail = redact(blob.splitlines()[0][:180])
                    break
            except Exception:  # noqa: BLE001
                continue
    return {
        "provider": "openai",
        "profile": profile,
        "auth": "codex",
        "cli_present": health.available,
        "detail": health.detail,
        "auth_probe": auth_detail,
        "models": [row.id for row in adapter.models()],
        "catalog_source": adapter.catalog_source,
        "next": "Use official Codex CLI login if auth_probe is UNKNOWN, then `python -m aihq providers --test codex`. Do not paste tokens into YAML.",
        "enabled": health.available,
        "priority": 1,
        "healthy": health.available,
    }
