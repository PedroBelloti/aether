"""Implementação concreta da Memory sobre SQLite.

Slice 1: append + leitura de episodes. Facts e busca full-text (FTS5) entram no Slice 4.
"""

from __future__ import annotations

from typing import Any

from aether.memory.models import Episode, Fact
from aether.memory.sqlite_store import SqliteStore
from aether.telemetry import get_logger

logger = get_logger(__name__)

_INSERT_EPISODE = """
INSERT INTO episodes (
    id, session_id, timestamp, cognitive_engine, input_modality,
    user_input, aether_response, intent_type, tokens_used, latency_ms
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT_RECENT_BY_SESSION = """
SELECT id, session_id, timestamp, cognitive_engine, input_modality,
       user_input, aether_response, intent_type, tokens_used, latency_ms
FROM episodes
ORDER BY timestamp DESC
LIMIT ?
"""


class Memory:
    """Persistência de episodes via SqliteStore.

    Métodos de facts ficam como no-op / lista vazia no Slice 1 — Slice 4 implementa.
    """

    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    # --- Facts (Slice 4) -----------------------------------------------------

    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]:
        return []

    async def set_fact(self, key: str, value: str, category: str) -> None:
        return None

    async def remove_fact(self, key: str) -> None:
        return None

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
        rows = await self._store.fetchall(_SELECT_RECENT_BY_SESSION, (n,))
        return [_row_to_episode(row) for row in rows]

    async def search_episodes(self, query: str, limit: int) -> list[Episode]:
        # Slice 4 implementa via FTS5.
        return []


def _row_to_episode(row: tuple[Any, ...]) -> Episode:
    # Pydantic valida tipos no construtor; mypy fica satisfeito com Any nas cells.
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
    )
