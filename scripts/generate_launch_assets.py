"""Generate public launch assets (stdlib only). Writes docs/assets/hero-terminal.svg."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

LINES = [
    "AI HQ 5.2                          AUTO  ● READY",
    "personal AI efficiency coach",
    "────────────────────────────────────────────────",
    "COACH",
    "[N] Do I need AI?   [P] Optimize a prompt   [A] Audit",
    "────────────────────────────────────────────────",
    "ASK HQ",
    "> What is 15% of 80?",
    "",
    "TOOL ROUTE   calculator",
    "AI usage     NONE",
    "Cost         €0.00  MEASURED",
    "",
    "[N] need AI   [P] prompt   [A] audit   [Q] quit",
]

SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="520" viewBox="0 0 920 520" role="img" aria-label="AI HQ terminal home screen demo">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="100%" stop-color="#161b22"/>
    </linearGradient>
    <filter id="shadow" x="-2%" y="-2%" width="104%" height="104%">
      <feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#000" flood-opacity="0.45"/>
    </filter>
  </defs>
  <rect width="920" height="520" rx="16" fill="url(#bg)"/>
  <rect x="24" y="24" width="872" height="472" rx="10" fill="#010409" stroke="#30363d" stroke-width="2" filter="url(#shadow)"/>
  <text x="48" y="72" fill="#f0f6fc" font-family="Consolas, 'Cascadia Mono', 'Courier New', monospace" font-size="22" font-weight="700">AI HQ 5.2</text>
  <text x="720" y="72" fill="#3fb950" font-family="Consolas, monospace" font-size="16">● READY</text>
  <text x="48" y="98" fill="#8b949e" font-family="Consolas, monospace" font-size="14">personal AI efficiency coach</text>
  <line x1="48" y1="112" x2="872" y2="112" stroke="#30363d" stroke-width="1"/>
  <text x="48" y="142" fill="#d29922" font-family="Consolas, monospace" font-size="14">COACH</text>
  <text x="48" y="168" fill="#c9d1d9" font-family="Consolas, monospace" font-size="13">[N] Do I need AI?   [P] Optimize a prompt   [A] Audit my workflow</text>
  <line x1="48" y1="184" x2="872" y2="184" stroke="#30363d" stroke-width="1"/>
  <text x="48" y="214" fill="#58a6ff" font-family="Consolas, monospace" font-size="14">ASK HQ</text>
  <text x="48" y="242" fill="#c9d1d9" font-family="Consolas, monospace" font-size="15">&gt; What is 15% of 80?</text>
  <text x="48" y="286" fill="#8b949e" font-family="Consolas, monospace" font-size="13">TOOL ROUTE</text>
  <text x="200" y="286" fill="#3fb950" font-family="Consolas, monospace" font-size="13">calculator</text>
  <text x="48" y="312" fill="#8b949e" font-family="Consolas, monospace" font-size="13">AI usage</text>
  <text x="200" y="312" fill="#3fb950" font-family="Consolas, monospace" font-size="13" font-weight="700">NONE</text>
  <text x="48" y="338" fill="#8b949e" font-family="Consolas, monospace" font-size="13">Cost</text>
  <text x="200" y="338" fill="#c9d1d9" font-family="Consolas, monospace" font-size="13">€0.00  MEASURED</text>
  <text x="48" y="392" fill="#f0883e" font-family="Consolas, monospace" font-size="12" font-weight="700">AI HQ saved an AI call by not using AI.</text>
  <text x="48" y="448" fill="#6e7681" font-family="Consolas, monospace" font-size="12">[N] need AI   [P] prompt   [A] audit   [K] commands   [Q] quit</text>
  <text x="48" y="478" fill="#484f58" font-family="Consolas, monospace" font-size="11">DEMO DATA · offline · no API keys</text>
</svg>
"""


def main() -> None:
    hero = OUT / "hero-terminal.svg"
    hero.write_text(SVG, encoding="utf-8")
    txt = OUT / "hero-terminal.txt"
    txt.write_text("\n".join(LINES) + "\n", encoding="utf-8")
    print(f"wrote {hero}")
    print(f"wrote {txt}")


if __name__ == "__main__":
    main()
