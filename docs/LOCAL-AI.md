# Local AI — Qwen 3.8, Muse Glimmer, Unsloth Studio

These backends are interchangeable OpenAI-compatible (or Ollama) engines. The router scores capabilities; it does not care which process owns the port. **None of these are SMART auto-routes until a local-lab profile is promoted.**

## Unsloth Studio

Two different listeners:

| Listener | Default port | Role |
| --- | --- | --- |
| Unsloth Studio UI proxy | 8888 | Studio built-in tools (`web_search`, `python`, `terminal`). Not a drop-in OpenAI `tools`/`tool_choice` server. |
| `llama-server` via Unsloth/llama.cpp | 8001 | OpenAI-compatible `/v1/models` and `/v1/chat/completions`. Use this for HQ agent tool calling. |

HQ probes `UNSLOTH_BASE_URL` (default `http://127.0.0.1:8001`), then `UNSLOTH_STUDIO_URL` (`http://127.0.0.1:8888`), then 8000.

```powershell
$env:UNSLOTH_BASE_URL = "http://127.0.0.1:8001"
python -m aihq providers
python -m aihq benchmark --runtimes
```

Optional key: `UNSLOTH_API_KEY` or `LOCAL_INFERENCE_KEY` (any string is accepted; never commit it).

For external agents, Unsloth documents `--disable-tools` on Studio so the agent's own tools are not swallowed.

## Qwen 3.8

Official weights: `Qwen/Qwen3.8-27B` (Apache-2.0). Thinking is **on by default**. HQ maps complexity to official knobs:

| Complexity | `enable_thinking` | `reasoning_effort` |
| --- | --- | --- |
| simple | false | low |
| medium | true | low |
| complex (coding) | true | medium |
| complex debug/architecture/agent | true | xhigh |

Local OpenAI-compat servers get both top-level `enable_thinking` and `chat_template_kwargs.enable_thinking`. Qwen Cloud (DashScope) uses top-level `enable_thinking`; nested kwargs are ignored there.

Cloud adapter `qwen`:

- Base URL: `QWEN_BASE_URL` or `DASHSCOPE_BASE_URL`, else `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`
- Auth: `DASHSCOPE_API_KEY` or `QWEN_API_KEY`
- Default model id: `QWEN_MODEL` or `qwen3.8-plus` (confirm with `/v1/models`; hosted Qwen3.8-27B may still be listed as coming soon)
- `auto_route: false` until you promote it

27B BF16 does not fit this 14 GB machine. The legitimate local identity is still Qwen3.8-27B, served as Unsloth `UD-IQ2_XXS` GGUF (~9.01 GB) with 512-token context (`SAFE_LIMITED_CONTEXT`). Do not substitute a different Qwen generation.

```powershell
python -m aihq local setup
python -m aihq fleet
python -m aihq lab discover
```

Profiles: `qwen_fast`, `qwen_balanced`, `qwen_reasoning`, `qwen_coding`, `qwen_agent`, `qwen_local`.

## Muse Glimmer

Official identity: `meta-models/Muse-Glimmer-30B` (Apache-2.0). There is no official sub-30B dense checkpoint. The practical local file is Unsloth `Muse-Glimmer-30B-UD-IQ2_XXS.gguf` (~10.75 GB), sequential-load only on this RAM class. Vision needs `mmproj-kquant.gguf`. DFlash is optional — measure.

Do **not** assume Glimmer beats Qwen. HQ uses it for cheap repetitive / local agent work only after `local-lab` promotion.

```powershell
python -m aihq benchmark --local-models
```

## llama.cpp / Ollama

Same interchangeability:

- Ollama: `http://127.0.0.1:11434`
- llama.cpp: `LLAMACPP_BASE_URL` or ports 8080/8081
- generic OpenAI local: `LOCAL_OPENAI_BASE_URL` or 1234/1235

## Promote a measured model

```powershell
python -m aihq local setup
python -m aihq lab discover
python -m aihq lab benchmark
python -m aihq lab compare
python -m aihq lab winners
python -m aihq lab promote qwen3.8-27b
python -m aihq fleet
python -m aihq why
```

1. Discover / estimate: `python -m aihq lab discover` (or `python -m aihq benchmark --local`)
2. Live probe only if the runtime is up and a quant fits.
3. Promote writes `data/local-lab/promoted-overlay.json` (`auto_promote` is off in `config/local/candidates.yaml`).
4. SMART/LOCAL/BEST may then pick it when it clears the task floor.

## Adding another model later

1. Register provider (or reuse OpenAI-compat).
2. Add a capabilities row (`auto_route: false` until measured).
3. Optional: local-lab candidate + profile in `config/routing/profiles.yaml`.
4. `python -m aihq providers --test <id>` and a unit test for extras/quirks.
