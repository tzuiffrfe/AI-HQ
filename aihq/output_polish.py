"""Two-pass output polish — improve communication without re-solving."""

from __future__ import annotations

import re
from dataclasses import dataclass

from aihq.types import TaskClass


@dataclass
class PolishReport:
    original: str
    polished: str
    changes: list[str]
    skipped: bool

    @property
    def changed(self) -> bool:
        return self.polished != self.original


_ROBOTIC = re.compile(
    r"(?i)\b(certainly!?|absolutely!?|i'd be delighted|great question|as an ai|i hope this helps|"
    r"let me know if you|feel free to ask|to assist you with that)\b"
)
_REPEAT_CONCLUSION = re.compile(r"(?i)(in conclusion|to summarize|overall,|in summary,)")
_DISCLAIMER = re.compile(r"(?i)\b(i should note|it's important to note|please note that|disclaimer:)")


def _dedupe_paragraphs(text: str) -> tuple[str, bool]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) < 2:
        return text, False
    seen: set[str] = set()
    unique = []
    for p in paragraphs:
        key = re.sub(r"\s+", " ", p.lower())[:120]
        if key in seen:
            continue
        seen.add(key)
        unique.append(p)
    if len(unique) == len(paragraphs):
        return text, False
    return "\n\n".join(unique), True


def _trim_robotic(text: str) -> tuple[str, bool]:
    changed = False
    out = text
    for _ in range(3):
        new = _ROBOTIC.sub("", out)
        if new != out:
            changed = True
            out = new
    out = re.sub(r"\s{2,}", " ", out).strip()
    out = re.sub(r"^[!.,\s]+", "", out)
    return out, changed


def _compress_repetition(text: str) -> tuple[str, bool]:
    matches = list(_REPEAT_CONCLUSION.finditer(text))
    if len(matches) <= 1:
        return text, False
    cut = matches[1].start()
    return text[:cut].rstrip(), True


def should_polish(task: TaskClass, *, inference_path: str = "model", already_good: bool = False) -> bool:
    if already_good:
        return False
    if inference_path in {"deterministic", "cache", "transform", "quality_amplify"}:
        return False
    if task in {TaskClass.CLASSIFICATION, TaskClass.EXTRACTION}:
        return False
    return True


def polish_pass(
    text: str,
    *,
    user_text: str = "",
    task: TaskClass = TaskClass.CONVERSATION,
    style: str = "natural",
) -> PolishReport:
    """Pass 2: improve communication without changing the solution."""
    changes: list[str] = []
    out = text

    out, ch = _trim_robotic(out)
    if ch:
        changes.append("removed_robotic_phrasing")

    out, ch = _dedupe_paragraphs(out)
    if ch:
        changes.append("deduped_paragraphs")

    out, ch = _compress_repetition(out)
    if ch:
        changes.append("compressed_repeat_conclusion")

    if style == "concise" and len(out) > 900:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", out) if p.strip()]
        if len(paragraphs) > 3:
            out = "\n\n".join(paragraphs[:3])
            changes.append("concise_trim")

    if user_text and "?" in user_text and not out.lstrip().lower().startswith(("yes", "no", "the ", "it ", "this ", "that ", "i ", "we ", "you ")):
        first_q = user_text.strip().split("?")[0].split(".")[-1].strip()
        if first_q and len(first_q) < 80:
            pass

    lines = out.split("\n", 1)
    first = lines[0]
    if len(first) > 180 and first.lower().startswith(("sure", "of course", "happy to")):
        out = lines[1] if len(lines) > 1 else out
        changes.append("direct_opening")

    if _DISCLAIMER.search(out) and task not in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        out = _DISCLAIMER.sub("", out)
        changes.append("trimmed_disclaimer")

    return PolishReport(original=text, polished=out.strip(), changes=changes, skipped=not changes)
