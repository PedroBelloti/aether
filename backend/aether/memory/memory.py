"""Implementação concreta da Memory sobre SQLite.

Slice 4: facts (CRUD com UPSERT) e busca FTS5 em episodes habilitadas.
A sincronia da virtual table `episodes_fts` é feita por triggers no SQLite
(ver migration 003) — Memory não precisa atualizar duas tabelas.
"""

from __future__ import annotations

import re
import time
from typing import Any

from aether.memory.models import Episode, Fact
from aether.memory.sqlite_store import SqliteStore
from aether.telemetry import get_logger

logger = get_logger(__name__)

# Pink Cósmico (#FF46A3 ≈ ANSI 256-color 201) — wrap em volta do termo
# encontrado pelo snippet do FTS5. Os escape codes vêm direto do SQLite,
# então o CLI recebe a string já formatada pra escrever no terminal.
_SNIPPET_MARK_OPEN = "\x1b[38;5;201m"
_SNIPPET_MARK_CLOSE = "\x1b[0m"
_SNIPPET_ELLIPSIS = "…"
_SNIPPET_MAX_TOKENS = 15


_INSERT_EPISODE = """
INSERT INTO episodes (
    id, session_id, timestamp, cognitive_engine, input_modality,
    user_input, aether_response, intent_type, tokens_used, latency_ms
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT_RECENT = """
SELECT id, session_id, timestamp, cognitive_engine, input_modality,
       user_input, aether_response, intent_type, tokens_used, latency_ms
FROM episodes
ORDER BY timestamp DESC
LIMIT ?
"""

_UPSERT_FACT = """
INSERT INTO facts (key, value, category, created_at, updated_at)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT(key) DO UPDATE SET
    value = excluded.value,
    category = excluded.category,
    updated_at = excluded.updated_at
"""

_SELECT_FACTS_ALL = """
SELECT key, value, category, created_at, updated_at
FROM facts
ORDER BY category, key
"""

_DELETE_FACT = "DELETE FROM facts WHERE key = ?"

_COUNT_FACTS = "SELECT COUNT(*) FROM facts"

_SEED_FACTS: tuple[tuple[str, str, str], ...] = (
    ("user_name", "Belloti", "profile"),
    ("os", "Fedora KDE Plasma", "profile"),
    ("distro", "Fedora", "profile"),
)


# FTS5 tem dezenas de tokens com semântica especial (* " : ( ) - + ^ ? ! …).
# Em vez de listá-los, descartamos tudo que não é word-char (letras unicode,
# dígitos, underscore) e ficamos só com whitespace. `\w` em Python 3 já cobre
# letras acentuadas por default. Cada token sobrevivente vai entre aspas
# duplas — FTS5 interpreta como busca literal, múltiplos = AND implícito.
_FTS_NONWORD_RE = re.compile(r"[^\w\s]", re.UNICODE)


def _sanitize_fts_query(query: str) -> str:
    """Higieniza pro operador MATCH do FTS5.

    Retorna string vazia se sobrar nada — caller deve evitar tocar o SQLite.
    """
    cleaned = _FTS_NONWORD_RE.sub(" ", query.strip())
    tokens = [t for t in cleaned.split() if t]
    if not tokens:
        return ""
    return " ".join(f'"{t}"' for t in tokens)


class Memory:
    """Persistência de facts (Slice 4) e episodes (Slice 1) via SqliteStore."""

    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    # --- Facts ---------------------------------------------------------------

    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]:
        if categories:
            # SQLite não suporta `IN (?)` com tuple-binding direto via aiosqlite;
            # geramos placeholders dinamicamente. `placeholders` é só "?,?,?…"
            # (string estática repetida); os valores reais vão bound como params,
            # então não há risco de SQL injection.
            placeholders = ",".join("?" for _ in categories)
            sql = f"SELECT key, value, category, created_at, updated_at FROM facts WHERE category IN ({placeholders}) ORDER BY category, key"  # noqa: S608, E501 - só placeholders interpolados, params bound
            rows = await self._store.fetchall(sql, tuple(categories))
        else:
            rows = await self._store.fetchall(_SELECT_FACTS_ALL)
        return [_row_to_fact(row) for row in rows]

    async def set_fact(self, key: str, value: str, category: str) -> None:
        now = int(time.time() * 1000)
        await self._store.execute(_UPSERT_FACT, (key, value, category, now, now))
        logger.info("fact_set", key=key, category=category)

    async def remove_fact(self, key: str) -> None:
        await self._store.execute(_DELETE_FACT, (key,))
        logger.info("fact_removed", key=key)

    async def ensure_seed(self) -> None:
        """Popula os facts iniciais de profile na 1ª boot (idempotente).

        Roda apenas se a tabela `facts` estiver totalmente vazia — assim Belloti
        pode remover qualquer um dos seeds depois sem que ressurjam num restart.
        Se ele remover *todos* os facts e reiniciar, os seeds voltam (decisão
        consciente pra ter um piso mínimo).
        """
        row = await self._store.fetchone(_COUNT_FACTS)
        count = int(row[0]) if row is not None else 0
        if count > 0:
            return
        now = int(time.time() * 1000)
        for key, value, category in _SEED_FACTS:
            await self._store.execute(_UPSERT_FACT, (key, value, category, now, now))
        logger.info("facts_seeded", n=len(_SEED_FACTS))

    # --- Episodes ------------------------------------------------------------

    async def record_episode(self, episode: Episode) -> None:
        await self._store.execute(
            _INSERT_EPISODE,
            (
                episode.id,
                episode.session_id,
                episode.timestamp,
                episode.cognitive_engine,
                episode.input_modality,
                episode.user_input,
                episode.aether_response,
                episode.intent_type,
                episode.tokens_used,
                episode.latency_ms,
            ),
        )
        logger.debug("episode_recorded", id=episode.id, session_id=episode.session_id)

    async def get_recent_episodes(self, n: int) -> list[Episode]:
        rows = await self._store.fetchall(_SELECT_RECENT, (n,))
        return [_row_to_episode(row) for row in rows]

    async def search_episodes(self, query: str, limit: int) -> list[Episode]:
        sanitized = _sanitize_fts_query(query)
        if not sanitized:
            return []
        sql = """
            SELECT e.id, e.session_id, e.timestamp, e.cognitive_engine, e.input_modality,
                   e.user_input, e.aether_response, e.intent_type, e.tokens_used, e.latency_ms,
                   snippet(episodes_fts, -1, ?, ?, ?, ?) AS snippet
            FROM episodes_fts
            JOIN episodes e ON e.rowid = episodes_fts.rowid
            WHERE episodes_fts MATCH ?
            ORDER BY rank
            LIMIT ?
        """
        rows = await self._store.fetchall(
            sql,
            (
                _SNIPPET_MARK_OPEN,
                _SNIPPET_MARK_CLOSE,
                _SNIPPET_ELLIPSIS,
                _SNIPPET_MAX_TOKENS,
                sanitized,
                limit,
            ),
        )
        return [_row_to_episode(row, with_snippet=True) for row in rows]


def _row_to_episode(row: tuple[Any, ...], *, with_snippet: bool = False) -> Episode:
    return Episode(
        id=row[0],
        session_id=row[1],
        timestamp=row[2],
        cognitive_engine=row[3],
        input_modality=row[4],
        user_input=row[5],
        aether_response=row[6],
        intent_type=row[7],
        tokens_used=row[8],
        latency_ms=row[9],
        snippet=row[10] if with_snippet else None,
    )


def _row_to_fact(row: tuple[Any, ...]) -> Fact:
    return Fact(
        key=row[0],
        value=row[1],
        category=row[2],
        created_at=row[3],
        updated_at=row[4],
    )
