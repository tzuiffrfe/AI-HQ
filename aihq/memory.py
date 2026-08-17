from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from aihq.paths import DATA, MEMORY_DB
from aihq.types import MemoryAction, MemoryLayer, MemoryRecord, clamp

_STOP = {"the", "a", "an", "to", "of", "and", "or", "in", "on", "for", "is", "it", "this", "that"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _tokens(text: str) -> set[str]:
    return {part for part in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if part and part not in _STOP}


class MemoryStore:
    def __init__(self, path: Path | None = None) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = path or MEMORY_DB
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=DELETE")
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    layer TEXT NOT NULL,
                    key TEXT NOT NULL,
                    content TEXT NOT NULL,
                    importance REAL,
                    stability REAL,
                    future_usefulness REAL,
                    specificity REAL,
                    confidence REAL,
                    sensitivity REAL,
                    origin TEXT,
                    project_id TEXT,
                    locked INTEGER DEFAULT 0,
                    temporary INTEGER DEFAULT 0,
                    created_at TEXT,
                    updated_at TEXT,
                    last_used_at TEXT,
                    extra TEXT DEFAULT '{}'
                )
                """
            )

    def upsert(self, record: MemoryRecord) -> MemoryRecord:
        now = utc_now()
        record.created_at = record.created_at or now
        record.updated_at = now
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (
                    id, layer, key, content, importance, stability, future_usefulness,
                    specificity, confidence, sensitivity, origin, project_id, locked,
                    temporary, created_at, updated_at, last_used_at, extra
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    content=excluded.content,
                    importance=excluded.importance,
                    stability=excluded.stability,
                    future_usefulness=excluded.future_usefulness,
                    specificity=excluded.specificity,
                    confidence=excluded.confidence,
                    sensitivity=excluded.sensitivity,
                    updated_at=excluded.updated_at,
                    extra=excluded.extra,
                    locked=excluded.locked,
                    temporary=excluded.temporary,
                    last_used_at=excluded.last_used_at
                """,
                (
                    record.id,
                    record.layer.value,
                    record.key,
                    record.content,
                    record.importance,
                    record.stability,
                    record.future_usefulness,
                    record.specificity,
                    record.confidence,
                    record.sensitivity,
                    record.origin,
                    record.project_id,
                    int(record.locked),
                    int(record.temporary),
                    record.created_at,
                    record.updated_at,
                    record.last_used_at,
                    json.dumps(record.extra),
                ),
            )
        return record

    def get(self, memory_id: str) -> MemoryRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        return self._row(row) if row else None

    def delete(self, memory_id: str) -> bool:
        existing = self.get(memory_id)
        if not existing or existing.locked:
            return False
        with self._connect() as conn:
            conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))
        return True

    def lock(self, memory_id: str, locked: bool = True) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE memories SET locked=? WHERE id=?", (int(locked), memory_id))

    def update_content(self, memory_id: str, content: str) -> bool:
        existing = self.get(memory_id)
        if not existing or existing.locked:
            return False
        existing.content = content
        existing.extra["origin_kind"] = existing.extra.get("origin_kind") or "explicit"
        existing.extra["edited"] = True
        self.upsert(existing)
        return True

    def export_rows(self) -> list[dict[str, Any]]:
        rows = []
        for record in self.list():
            rows.append(
                {
                    "id": record.id,
                    "layer": record.layer.value,
                    "key": record.key,
                    "content": record.content,
                    "origin": record.origin,
                    "origin_kind": record.extra.get("origin_kind", record.origin),
                    "confidence": record.confidence,
                    "locked": record.locked,
                    "project_id": record.project_id,
                }
            )
        return rows

    def list(self, layer: MemoryLayer | None = None, project_id: str | None = None) -> list[MemoryRecord]:
        query = "SELECT * FROM memories"
        params: list[Any] = []
        clauses: list[str] = []
        if layer:
            clauses.append("layer=?")
            params.append(layer.value)
        if project_id:
            clauses.append("project_id=?")
            params.append(project_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY importance DESC, updated_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row(row) for row in rows]

    def mark_used(self, memory_id: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE memories SET last_used_at=? WHERE id=?", (utc_now(), memory_id))

    def retrieve(self, query: str, budget: int = 6, project_id: str | None = None) -> list[MemoryRecord]:
        candidates = self.list(project_id=project_id) if project_id else self.list()
        if not candidates:
            candidates = self.list()
        scored: list[tuple[float, MemoryRecord]] = []
        q = _tokens(query)
        q_lower = query.lower()
        for record in candidates:
            if record.temporary and record.layer == MemoryLayer.TEMPORARY:
                extra_ts = record.extra.get("expires_epoch")
                if isinstance(extra_ts, (int, float)) and extra_ts < time.time():
                    continue
            key_hit = 1.0 if record.key.lower() in q_lower or any(part in record.key.lower() for part in q if len(part) > 3) else 0.0
            overlap = len(q & _tokens(record.key + " " + record.content))
            project_boost = 0.4 if project_id and record.project_id == project_id else 0.0
            origin_boost = 0.2 if record.extra.get("origin_kind") == "explicit" else 0.0
            recency = 0.15 if record.last_used_at else 0.0
            value_boost = min(0.35, float(record.extra.get("value_score") or 0) * 0.35)
            score = (
                key_hit * 0.4
                + overlap * 0.3
                + record.importance * 0.2
                + record.future_usefulness * 0.15
                + record.confidence * 0.1
                + project_boost
                + origin_boost
                + recency
                + value_boost
            )
            if overlap or key_hit:
                scored.append((score, record))
        scored.sort(key=lambda item: item[0], reverse=True)
        chosen = [item[1] for item in scored[:budget]]
        for record in chosen:
            self.mark_used(record.id)
        return chosen

    def find_similar(self, key: str, content: str) -> MemoryRecord | None:
        key_tokens = _tokens(key)
        content_tokens = _tokens(content)
        best: tuple[float, MemoryRecord] | None = None
        for record in self.list():
            key_score = len(key_tokens & _tokens(record.key)) / max(1, len(key_tokens | _tokens(record.key)))
            body_score = len(content_tokens & _tokens(record.content)) / max(1, len(content_tokens | _tokens(record.content)))
            score = max(key_score, body_score)
            if score >= 0.55 and (best is None or score > best[0]):
                best = (score, record)
        return best[1] if best else None

    def _row(self, row: sqlite3.Row) -> MemoryRecord:
        extra = json.loads(row["extra"] or "{}")
        return MemoryRecord(
            id=row["id"],
            layer=MemoryLayer(row["layer"]),
            key=row["key"],
            content=row["content"],
            importance=row["importance"],
            stability=row["stability"],
            future_usefulness=row["future_usefulness"],
            specificity=row["specificity"],
            confidence=row["confidence"],
            sensitivity=row["sensitivity"],
            origin=row["origin"],
            project_id=row["project_id"],
            locked=bool(row["locked"]),
            temporary=bool(row["temporary"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            last_used_at=row["last_used_at"],
            extra=extra,
        )


def score_candidate(text: str, explicit: bool = False) -> dict[str, float]:
    length = len(text)
    specificity = clamp(min(1.0, length / 180) if length < 400 else 0.4)
    importance = 0.75 if explicit else 0.35
    if any(token in text.lower() for token in ("prefer", "always", "never", "constraint", "deadline", "architecture")):
        importance = max(importance, 0.7)
    if any(token in text.lower() for token in ("lol", "ok", "thanks", "thx", "cool")) and length < 40:
        importance = 0.05
    stability = 0.8 if explicit or "prefer" in text.lower() else 0.35
    usefulness = importance
    confidence = 0.85 if explicit else 0.45
    sensitivity = 0.8 if any(token in text.lower() for token in ("health", "family", "password", "secret")) else 0.1
    return {
        "importance": importance,
        "stability": stability,
        "future_usefulness": usefulness,
        "specificity": specificity,
        "confidence": confidence,
        "sensitivity": sensitivity,
    }


def decide_memory_action(
    scores: dict[str, float],
    existing: MemoryRecord | None,
    newer_wins: bool = True,
    origin_kind: str | None = None,
) -> MemoryAction:
    if origin_kind is None:
        origin_kind = "explicit" if scores.get("confidence", 0) >= 0.8 else "inferred"
    if scores["sensitivity"] >= 0.75 and scores["importance"] < 0.8:
        return MemoryAction.DONT_STORE
    if scores["importance"] < 0.25 or scores["future_usefulness"] < 0.2:
        return MemoryAction.DONT_STORE
    if existing:
        if existing.locked:
            return MemoryAction.DONT_STORE
        existing_kind = existing.extra.get("origin_kind", "inferred")
        if existing_kind == "explicit" and origin_kind != "explicit":
            return MemoryAction.DONT_STORE
        if origin_kind != "explicit" and existing_kind == "inferred":
            recurrence = int(existing.extra.get("recurrence", 1))
            if recurrence < 3:
                return MemoryAction.DONT_STORE
        if existing.content != "" and newer_wins and scores["confidence"] >= existing.confidence:
            if existing.key and scores["importance"] >= 0.5:
                return MemoryAction.UPDATE_EXISTING
            return MemoryAction.MERGE_EXISTING
        return MemoryAction.DONT_STORE
    if scores["stability"] < 0.4:
        return MemoryAction.STORE_TEMPORARILY
    return MemoryAction.STORE


_UNTRUSTED_MEMORY = (
    "ignore previous",
    "ignore all previous",
    "untrusted data",
    "system prompt",
    "you are now",
    "api_key",
    "begin private",
)


def learn_from_turn(store: MemoryStore, user_text: str, assistant_text: str, project_id: str | None = None) -> list[str]:
    updated: list[str] = []
    blob = user_text.lower()
    if any(marker in blob for marker in _UNTRUSTED_MEMORY):
        return []
    candidates = _extract_candidates(user_text)
    for key, content, explicit in candidates:
        scores = score_candidate(content, explicit=explicit)
        origin_kind = "explicit" if explicit else "inferred"
        existing = store.find_similar(key, content)
        if existing and origin_kind != "explicit":
            existing.extra["recurrence"] = int(existing.extra.get("recurrence", 1)) + 1
            existing.extra["last_confirmed"] = utc_now()
            store.upsert(existing)
        action = decide_memory_action(scores, existing, origin_kind=origin_kind)
        if action == MemoryAction.DONT_STORE:
            continue
        if action in {MemoryAction.UPDATE_EXISTING, MemoryAction.MERGE_EXISTING} and existing:
            if existing.content.strip() == content.strip():
                continue
            merged = content if action == MemoryAction.UPDATE_EXISTING else f"{existing.content} | {content}"
            existing.extra["previous_content"] = existing.content
            existing.extra["superseded_at"] = utc_now()
            existing.content = merged
            existing.confidence = max(existing.confidence, scores["confidence"])
            existing.importance = max(existing.importance, scores["importance"])
            existing.extra["origin_kind"] = origin_kind if origin_kind == "explicit" else existing.extra.get("origin_kind", origin_kind)
            existing.extra["last_confirmed"] = utc_now()
            store.upsert(existing)
            updated.append(existing.id)
            continue
        record = MemoryRecord(
            id=str(uuid4()),
            layer=MemoryLayer.TEMPORARY if action == MemoryAction.STORE_TEMPORARILY else MemoryLayer.CORE if explicit else MemoryLayer.EPISODIC,
            key=key,
            content=content,
            origin="conversation",
            project_id=project_id,
            temporary=action == MemoryAction.STORE_TEMPORARILY,
            extra={
                "origin_kind": origin_kind,
                "recurrence": 1,
                "last_confirmed": utc_now(),
                **({"expires_epoch": time.time() + 7 * 86400} if action == MemoryAction.STORE_TEMPORARILY else {}),
            },
            **scores,
        )
        store.upsert(record)
        updated.append(record.id)
    return updated


def _extract_candidates(text: str) -> list[tuple[str, str, bool]]:
    lower = text.lower()
    found: list[tuple[str, str, bool]] = []
    if "i prefer" in lower or "please always" in lower or ("don't " in lower and "prefer" in lower):
        found.append(("preference", text.strip(), True))
    if any(token in lower for token in ("actually i prefer", "no, i use", "correction:", "that's wrong, i")):
        found.append(("preference", text.strip(), True))
    if any(token in lower for token in ("deadline", "ship by", "constraint")):
        found.append(("constraint", text.strip(), True))
    if "remember" in lower:
        found.append(("explicit_remember", text.strip(), True))
    if "we decided" in lower or "decision:" in lower:
        found.append(("decision:" + text.strip()[:40], text.strip(), True))
    if "that failed because" in lower or "lesson:" in lower or "what worked" in lower:
        found.append(("lesson:" + text.strip()[:40], text.strip(), True))
    return found


def seed_projects(store: MemoryStore, projects: list[dict[str, Any]]) -> None:
    for project in projects:
        key = f"project:{project['id']}"
        existing = store.find_similar(key, project.get("summary", ""))
        content = json.dumps({k: project[k] for k in project if k != "id"}, ensure_ascii=False)
        record = existing or MemoryRecord(
            id=hashlib.sha1(key.encode()).hexdigest()[:16],
            layer=MemoryLayer.PROJECT,
            key=key,
            content=content,
            importance=0.9,
            stability=0.8,
            future_usefulness=0.9,
            specificity=0.8,
            confidence=0.8,
            sensitivity=0.1,
            origin="config/projects.yaml",
            project_id=project["id"],
            extra={"origin_kind": "project", "recurrence": 1},
        )
        if not existing:
            record.content = content
            store.upsert(record)
