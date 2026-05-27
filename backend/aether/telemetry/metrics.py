"""Logger de métricas (counters + timings) persistidas no SQLite.

Append-only — agregação acontece em query time via `fetch_summary()`. Isso
preserva a granularidade se um dia quisermos olhar timeseries por janela
temporal sem migration de dados.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from aether.memory.sqlite_store import SqliteStore


MetricType = Literal["counter", "timing"]


@dataclass(frozen=True, slots=True)
class MetricSummary:
    """Agregado de uma métrica retornado por `fetch_summary()`."""

    name: str
    type: MetricType
    count: int
    total: float
    avg: float
    min: float
    max: float


_INSERT_METRIC = """
INSERT INTO metrics (timestamp, metric_name, metric_type, value, tags_json)
VALUES (?, ?, ?, ?, ?)
"""

_SELECT_SUMMARY_ALL = """
SELECT metric_name, metric_type, COUNT(*), SUM(value), AVG(value), MIN(value), MAX(value)
FROM metrics
GROUP BY metric_name, metric_type
ORDER BY metric_name
"""

_SELECT_SUMMARY_SINCE = """
SELECT metric_name, metric_type, COUNT(*), SUM(value), AVG(value), MIN(value), MAX(value)
FROM metrics
WHERE timestamp >= ?
GROUP BY metric_name, metric_type
ORDER BY metric_name
"""


class MetricsLogger:
    """Acumula counters e timings no SQLite. Stateless do lado da aplicação."""

    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    async def increment(
        self,
        name: str,
        value: float = 1.0,
        tags: dict[str, str] | None = None,
    ) -> None:
        await self._record("counter", name, value, tags)

    async def timing(
        self,
        name: str,
        value_ms: float,
        tags: dict[str, str] | None = None,
    ) -> None:
        await self._record("timing", name, value_ms, tags)

    async def fetch_summary(
        self, since_ms: int | None = None
    ) -> list[MetricSummary]:
        """Agrega métricas por (name, type). `since_ms` é absoluto (epoch ms)."""
        if since_ms is None:
            rows = await self._store.fetchall(_SELECT_SUMMARY_ALL)
        else:
            rows = await self._store.fetchall(_SELECT_SUMMARY_SINCE, (since_ms,))
        return [_row_to_summary(row) for row in rows]

    async def _record(
        self,
        type_: MetricType,
        name: str,
        value: float,
        tags: dict[str, str] | None,
    ) -> None:
        tags_json = json.dumps(tags) if tags else None
        await self._store.execute(
            _INSERT_METRIC,
            (int(time.time() * 1000), name, type_, value, tags_json),
        )


def _row_to_summary(row: tuple[Any, ...]) -> MetricSummary:
    name, type_, count, total, avg, min_, max_ = row
    return MetricSummary(
        name=str(name),
        type=type_,  # tipo conferido pela coluna SQL — confiamos
        count=int(count),
        total=float(total or 0.0),
        avg=float(avg or 0.0),
        min=float(min_ or 0.0),
        max=float(max_ or 0.0),
    )
