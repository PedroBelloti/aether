"""Logger de auditoria para persistir ações no banco de dados SQLite."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from aether.memory.sqlite_store import SqliteStore


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """Linha da tabela `audit_log` desserializada (params_json -> dict)."""

    timestamp: int
    action_type: str
    target: str | None
    params: dict[str, Any] | None
    success: bool
    triggered_by: str
    cognitive_engine: str | None
    duration_ms: int | None


_SELECT_RECENT = """
SELECT timestamp, action_type, target, params_json, success,
       triggered_by, cognitive_engine_at_time, duration_ms
FROM audit_log
ORDER BY timestamp DESC
LIMIT ?
"""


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

    async def fetch_recent(self, limit: int = 10) -> list[AuditEntry]:
        """Retorna as últimas `limit` entradas ordenadas por timestamp DESC."""
        rows = await self._store.fetchall(_SELECT_RECENT, (limit,))
        return [_row_to_entry(row) for row in rows]


def _row_to_entry(row: tuple[Any, ...]) -> AuditEntry:
    (
        timestamp,
        action_type,
        target,
        params_json,
        success,
        triggered_by,
        cognitive_engine_at_time,
        duration_ms,
    ) = row
    params: dict[str, Any] | None = (
        json.loads(params_json) if params_json is not None else None
    )
    return AuditEntry(
        timestamp=int(timestamp),
        action_type=str(action_type),
        target=str(target) if target is not None else None,
        params=params,
        success=bool(success),
        triggered_by=str(triggered_by),
        cognitive_engine=(
            str(cognitive_engine_at_time) if cognitive_engine_at_time is not None else None
        ),
        duration_ms=int(duration_ms) if duration_ms is not None else None,
    )
