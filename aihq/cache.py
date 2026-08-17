from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from aihq.paths import CACHE_DB, DATA
from aihq.types import TaskClass

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\säöüß]", re.I)


def normalize_request(text: str) -> str:
    return _WS.sub(" ", _PUNCT.sub("", text.lower())).strip()


def exact_key(text: str, context: str, versions: str) -> str:
    return hashlib.sha256(f"{text}\n{context}\n{versions}".encode("utf-8")).hexdigest()


@dataclass
class CacheHit:
    level: str
    text: str
    provider: str
    model: str
    quality: float


class ResponseCache:
    _EVICT_EVERY = 20  # stores between expired-row sweeps

    def __init__(self, path: Path | None = None) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = path or CACHE_DB
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stores_since_evict = 0
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS answers (
                        exact_key TEXT PRIMARY KEY,
                        normalized TEXT,
                        intent TEXT,
                        task TEXT,
                        project TEXT,
                        versions TEXT,
                        context_fp TEXT,
                        provider TEXT,
                        model TEXT,
                        response TEXT,
                        quality REAL,
                        created REAL,
                        ttl REAL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS answers_lookup ON answers (task, versions, context_fp, normalized)")
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.execute("PRAGMA journal_mode=DELETE")
        return conn

    def lookup(
        self,
        text: str,
        *,
        task: TaskClass,
        context_fp: str,
        versions: str,
        project: str | None,
        allow_semantic: bool,
        now: float | None = None,
    ) -> CacheHit | None:
        now = now or time.time()
        key = exact_key(text, context_fp, versions)
        norm = normalize_request(text)
        conn = self._connect()
        try:
            with conn:
                row = conn.execute("SELECT * FROM answers WHERE exact_key=?", (key,)).fetchone()
                if row and row[12] + row[11] > now:
                    return CacheHit("L0", row[9], row[7], row[8], row[10])
                if not allow_semantic:
                    return None
                rows = conn.execute(
                    "SELECT * FROM answers WHERE task=? AND versions=? AND context_fp=? AND normalized=?",
                    (task.value, versions, context_fp, norm),
                ).fetchall()
            for row in rows:
                if row[12] + row[11] <= now:
                    continue
                return CacheHit("L1", row[9], row[7], row[8], row[10])
            return None
        finally:
            conn.close()

    def store(
        self,
        text: str,
        *,
        task: TaskClass,
        context_fp: str,
        versions: str,
        project: str | None,
        provider: str,
        model: str,
        response: str,
        quality: float,
        ttl: float,
        intent: str = "",
    ) -> None:
        key = exact_key(text, context_fp, versions)
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        key,
                        normalize_request(text),
                        intent,
                        task.value,
                        project or "",
                        versions,
                        context_fp,
                        provider,
                        model,
                        response,
                        quality,
                        time.time(),
                        ttl,
                    ),
                )
                self._stores_since_evict += 1
                if self._stores_since_evict >= self._EVICT_EVERY:
                    self._stores_since_evict = 0
                    conn.execute("DELETE FROM answers WHERE created + ttl < ?", (time.time(),))
        finally:
            conn.close()

    def stats(self) -> dict:
        conn = self._connect()
        try:
            with conn:
                count = conn.execute("SELECT COUNT(*) FROM answers").fetchone()[0]
        finally:
            conn.close()
        return {"entries": int(count)}
