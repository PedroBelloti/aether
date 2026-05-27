"""Interface da Memory. Episodes vivos desde Slice 1; facts e FTS5 no Slice 4."""

from __future__ import annotations

from typing import Protocol

from aether.memory.models import Episode, Fact


class IMemory(Protocol):
    # Facts
    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]: ...

    async def set_fact(self, key: str, value: str, category: str) -> None: ...

    async def remove_fact(self, key: str) -> None: ...

    async def ensure_seed(self) -> None: ...

    # Episodes
    async def record_episode(self, episode: Episode) -> None: ...

    async def get_recent_episodes(self, n: int) -> list[Episode]: ...

    async def search_episodes(self, query: str, limit: int) -> list[Episode]: ...
