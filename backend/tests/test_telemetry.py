"""Testes do MetricsLogger + AuditLogger.fetch_recent (Slice 5)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from aether.memory.sqlite_store import SqliteStore
from aether.telemetry import AuditLogger, MetricsLogger


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[SqliteStore]:
    s = SqliteStore(tmp_path / "test.db")
    await s.connect()
    try:
        yield s
    finally:
        await s.disconnect()


# --- MetricsLogger -------------------------------------------------------


async def test_increment_creates_counter(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.increment("intent.shortcut_hits")
    await m.increment("intent.shortcut_hits")
    summary = await m.fetch_summary()
    assert len(summary) == 1
    s = summary[0]
    assert s.name == "intent.shortcut_hits"
    assert s.type == "counter"
    assert s.count == 2
    assert s.total == 2.0


async def test_increment_with_custom_value_accumulates(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.increment("llm.tokens.input", value=150.0)
    await m.increment("llm.tokens.input", value=200.0)
    summary = await m.fetch_summary()
    s = summary[0]
    assert s.total == 350.0
    assert s.count == 2
    assert s.avg == 175.0


async def test_timing_records_observations(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.timing("llm.latency", 1234.0)
    await m.timing("llm.latency", 800.0)
    await m.timing("llm.latency", 2000.0)
    summary = await m.fetch_summary()
    s = next(x for x in summary if x.name == "llm.latency")
    assert s.type == "timing"
    assert s.count == 3
    assert s.min == 800.0
    assert s.max == 2000.0
    assert abs(s.avg - (1234.0 + 800.0 + 2000.0) / 3) < 0.001


async def test_fetch_summary_groups_by_name_and_type(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.increment("intent.shortcut_hits")
    await m.increment("intent.escalated")
    await m.timing("llm.latency", 500.0)
    summary = await m.fetch_summary()
    names = {s.name for s in summary}
    assert names == {"intent.shortcut_hits", "intent.escalated", "llm.latency"}


async def test_fetch_summary_filters_by_since_ms(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.increment("foo")
    await asyncio.sleep(0.03)
    cutoff_ms = int(time.time() * 1000)
    await asyncio.sleep(0.03)
    await m.increment("foo")
    await m.increment("foo")
    summary = await m.fetch_summary(since_ms=cutoff_ms)
    foo = next((s for s in summary if s.name == "foo"), None)
    assert foo is not None
    assert foo.count == 2  # só os 2 inseridos depois do cutoff


async def test_increment_with_tags_persists(store: SqliteStore) -> None:
    m = MetricsLogger(store)
    await m.increment(
        "intent.shortcut_hits",
        tags={"rule": "open_app_by_name", "action": "open_app"},
    )
    # Tags vão no payload bruto; o fetch_summary agrega independente delas.
    # Confirma simplesmente que o INSERT aceitou.
    rows = await store.fetchall(
        "SELECT tags_json FROM metrics WHERE metric_name = ?",
        ("intent.shortcut_hits",),
    )
    assert len(rows) == 1
    assert "open_app_by_name" in str(rows[0][0])


# --- AuditLogger.fetch_recent -------------------------------------------


async def test_audit_fetch_recent_orders_desc(store: SqliteStore) -> None:
    a = AuditLogger(store)
    await a.record_audit(action_type="open_app", success=True, triggered_by="t1", target="a")
    await asyncio.sleep(0.02)
    await a.record_audit(action_type="close_app", success=False, triggered_by="t2", target="b")
    entries = await a.fetch_recent(limit=5)
    assert len(entries) == 2
    assert entries[0].action_type == "close_app"  # mais recente primeiro
    assert entries[1].action_type == "open_app"


async def test_audit_fetch_recent_decodes_params(store: SqliteStore) -> None:
    a = AuditLogger(store)
    await a.record_audit(
        action_type="open_app",
        success=True,
        triggered_by="t",
        params={"name": "firefox", "extra": "info"},
    )
    entries = await a.fetch_recent(limit=5)
    assert entries[0].params == {"name": "firefox", "extra": "info"}


async def test_audit_fetch_recent_handles_null_params(store: SqliteStore) -> None:
    a = AuditLogger(store)
    await a.record_audit(action_type="list_windows", success=True, triggered_by="t")
    entries = await a.fetch_recent(limit=5)
    assert entries[0].params is None


async def test_audit_fetch_recent_limit_clamps(store: SqliteStore) -> None:
    a = AuditLogger(store)
    for i in range(15):
        await a.record_audit(action_type=f"a{i}", success=True, triggered_by="t")
    entries = await a.fetch_recent(limit=5)
    assert len(entries) == 5


async def test_audit_fetch_recent_success_bool_conversion(store: SqliteStore) -> None:
    a = AuditLogger(store)
    await a.record_audit(action_type="ok", success=True, triggered_by="t")
    await a.record_audit(action_type="ko", success=False, triggered_by="t")
    entries = await a.fetch_recent(limit=5)
    by_name = {e.action_type: e.success for e in entries}
    assert by_name["ok"] is True
    assert by_name["ko"] is False
