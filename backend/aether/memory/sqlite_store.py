"""Wrapper aiosqlite com bootstrap automático de migrations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import aiosqlite

from aether.shared.errors import PersistenceError
from aether.telemetry import get_logger

logger = get_logger(__name__)

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class SqliteStore:
    """Conexão aiosqlite singleton. Aplica migrations no connect() de forma idempotente.

    Migrations são arquivos .sql em `migrations/`, executados em ordem alfabética.
    Cada migration deve ser idempotente (usar `IF NOT EXISTS` etc) — Slice 1 não traz
    tabela de tracking; Slice 4+ pode introduzir se precisar.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self._db_path)
        await self._conn.execute("PRAGMA foreign_keys = ON")
        await self._apply_migrations()
        logger.info("sqlite_connected", path=str(self._db_path))

    async def disconnect(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        conn = self._require_conn()
        await conn.execute(sql, params)
        await conn.commit()

    async def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        conn = self._require_conn()
        async with conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
        return [tuple(r) for r in rows]

    async def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> tuple[Any, ...] | None:
        conn = self._require_conn()
        async with conn.execute(sql, params) as cursor:
            row = await cursor.fetchone()
        return tuple(row) if row is not None else None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise PersistenceError("SQLite não conectado — chamar connect() antes.")
        return self._conn

    async def _apply_migrations(self) -> None:
        conn = self._require_conn()
        for path in sorted(_MIGRATIONS_DIR.glob("*.sql")):
            sql = path.read_text(encoding="utf-8")
            await conn.executescript(sql)
            logger.info("migration_applied", file=path.name)
        await conn.commit()
