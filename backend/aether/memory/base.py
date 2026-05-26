"""Interface de memória (SQLite). Implementação concreta entra no Slice 4."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel

from aether.shared.types import ModeName


class Fact(BaseModel):
    key: str
    value: str
    category: str
    created_at: int
    updated_at: int


class Episode(BaseModel):
    id: str
    session_id: str
    timestamp: int
    mode: ModeName
    cognitive_engine: str  # 'claude' | 'gemini'
    input_modality: str  # 'text' | 'voice'
    user_input: str
    aether_response: str
    intent_type: str | None = None
    tokens_used: int | None = None
    latency_ms: int | None = None


class IMemory(Protocol):
    # Facts
    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]: ...

    async def set_fact(self, key: str, value: str, category: str) -> None: ...

    async def remove_fact(self, key: str) -> None: ...

    # Episodes
    async def record_episode(self, episode: Episode) -> None: ...

    async def get_recent_episodes(self, n: int) -> list[Episode]: ...

    async def search_episodes(self, query: str, limit: int) -> list[Episode]: ...
