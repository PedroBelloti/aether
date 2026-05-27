"""Logger de auditoria para persistir ações no banco de dados SQLite."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from aether.memory.sqlite_store import SqliteStore


class AuditLogger:
    """Registra ações do sistema operacional executadas pelo assistente no SQLite."""

    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    async def record_audit(
        self,
        action_type: str,
        success: bool,
        triggered_by: str,
        target: str | None = None,
        params: dict[str, Any] | None = None,
        cognitive_engine: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        """Salva uma entrada na tabela de auditoria `audit_log`."""
        sql = """
            INSERT INTO audit_log (
                timestamp, action_type, target, params_json, success,
                triggered_by, cognitive_engine_at_time, duration_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        params_json = json.dumps(params) if params is not None else None
        await self._store.execute(
            sql,
            (
                int(time.time() * 1000),
                action_type,
                target,
                params_json,
                1 if success else 0,
                triggered_by,
                cognitive_engine,
                duration_ms,
            ),
        )
