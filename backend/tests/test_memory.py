"""Testes da Memory (Slice 4 — facts CRUD + FTS5 search).

Cada teste roda em uma SqliteStore temporária (tmp_path/test.db). As migrations
são aplicadas no `connect()` — sem mocks de banco. Os triggers de sincronia
da virtual table `episodes_fts` são exercitados aqui também.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from aether.memory.memory import Memory
from aether.memory.models import Episode
from aether.memory.sqlite_store import SqliteStore


@pytest.fixture
async def memory(tmp_path: Path) -> AsyncIterator[Memory]:
    store = SqliteStore(tmp_path / "test.db")
    await store.connect()
    try:
        yield Memory(store)
    finally:
        await store.disconnect()


def _make_episode(id_: str, user_input: str, aether_response: str) -> Episode:
    return Episode(
        id=id_,
        session_id="test-session",
        timestamp=int(time.time() * 1000),
        cognitive_engine="gemini",
        input_modality="text",
        user_input=user_input,
        aether_response=aether_response,
    )


# --- Facts CRUD ----------------------------------------------------------


async def test_set_fact_inserts_new(memory: Memory) -> None:
    await memory.set_fact("prefers_language", "Python", "preference")
    facts = await memory.get_facts()
    assert len(facts) == 1
    f = facts[0]
    assert f.key == "prefers_language"
    assert f.value == "Python"
    assert f.category == "preference"
    assert f.created_at > 0
    assert f.updated_at >= f.created_at


async def test_set_fact_upsert_overwrites_value(memory: Memory) -> None:
    await memory.set_fact("color", "azul", "preference")
    before = (await memory.get_facts())[0]
    # Pequena espera pra garantir delta perceptível no updated_at.
    await asyncio.sleep(0.01)
    await memory.set_fact("color", "vermelho", "preference")
    after = (await memory.get_facts())[0]
    assert after.value == "vermelho"
    assert after.updated_at >= before.updated_at


async def test_get_facts_orders_by_category_then_key(memory: Memory) -> None:
    await memory.set_fact("c", "3", "z")
    await memory.set_fact("a", "1", "a")
    await memory.set_fact("b", "2", "a")
    facts = await memory.get_facts()
    assert [(f.category, f.key) for f in facts] == [
        ("a", "a"),
        ("a", "b"),
        ("z", "c"),
    ]


async def test_get_facts_filter_by_category(memory: Memory) -> None:
    await memory.set_fact("a", "1", "x")
    await memory.set_fact("b", "2", "y")
    await memory.set_fact("c", "3", "x")
    xs = await memory.get_facts(categories=["x"])
    assert sorted(f.key for f in xs) == ["a", "c"]


async def test_get_facts_filter_unknown_category_returns_empty(memory: Memory) -> None:
    await memory.set_fact("a", "1", "x")
    assert await memory.get_facts(categories=["zzz"]) == []


async def test_remove_fact_deletes(memory: Memory) -> None:
    await memory.set_fact("k", "v", "c")
    await memory.remove_fact("k")
    assert await memory.get_facts() == []


async def test_remove_fact_unknown_key_is_noop(memory: Memory) -> None:
    # Não deve explodir nem afetar outros facts.
    await memory.set_fact("k", "v", "c")
    await memory.remove_fact("does-not-exist")
    assert len(await memory.get_facts()) == 1


# --- ensure_seed ---------------------------------------------------------


async def test_ensure_seed_populates_when_empty(memory: Memory) -> None:
    assert await memory.get_facts() == []
    await memory.ensure_seed()
    keys = {f.key for f in await memory.get_facts()}
    assert {"user_name", "os", "distro"}.issubset(keys)


async def test_ensure_seed_is_noop_when_populated(memory: Memory) -> None:
    await memory.set_fact("custom", "value", "profile")
    await memory.ensure_seed()
    facts = await memory.get_facts()
    assert len(facts) == 1
    assert facts[0].key == "custom"


async def test_ensure_seed_idempotent_when_called_twice_on_empty(memory: Memory) -> None:
    await memory.ensure_seed()
    first_count = len(await memory.get_facts())
    await memory.ensure_seed()
    second_count = len(await memory.get_facts())
    assert first_count == second_count


# --- Episodes + FTS5 -----------------------------------------------------


async def test_search_episodes_finds_match(memory: Memory) -> None:
    await memory.record_episode(
        _make_episode("1", "explica REST", "REST é um estilo arquitetural.")
    )
    await memory.record_episode(
        _make_episode("2", "explica GraphQL", "GraphQL é uma query language.")
    )
    hits = await memory.search_episodes("REST", limit=10)
    assert len(hits) == 1
    assert hits[0].id == "1"


async def test_search_episodes_no_match_returns_empty(memory: Memory) -> None:
    await memory.record_episode(_make_episode("1", "abre firefox", "Firefox aberto."))
    assert await memory.search_episodes("kubernetes", limit=10) == []


async def test_search_episodes_returns_ansi_snippet(memory: Memory) -> None:
    await memory.record_episode(
        _make_episode("1", "preciso configurar nginx", "Vou te ajudar com nginx.")
    )
    hits = await memory.search_episodes("nginx", limit=5)
    assert len(hits) == 1
    snippet = hits[0].snippet
    assert snippet is not None
    assert "\x1b[38;5;201m" in snippet
    assert "\x1b[0m" in snippet


async def test_search_episodes_sanitizes_special_chars(memory: Memory) -> None:
    # Asteriscos órfãos, aspas, pontuação — não podem quebrar o MATCH do FTS5.
    await memory.record_episode(_make_episode("1", "olá mundo", "alou"))
    hits = await memory.search_episodes('"mundo*", olá??!', limit=10)
    assert len(hits) == 1


@pytest.mark.parametrize("empty_query", ["", "   ", '"*+-', "()"])
async def test_search_episodes_empty_after_sanitize(memory: Memory, empty_query: str) -> None:
    await memory.record_episode(_make_episode("1", "qualquer coisa", "resposta"))
    assert await memory.search_episodes(empty_query, limit=10) == []


async def test_get_recent_episodes_returns_no_snippet(memory: Memory) -> None:
    await memory.record_episode(_make_episode("1", "input", "response"))
    episodes = await memory.get_recent_episodes(10)
    assert len(episodes) == 1
    assert episodes[0].snippet is None
