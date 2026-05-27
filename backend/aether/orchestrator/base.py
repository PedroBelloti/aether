"""Interface do Orchestrator. Implementação concreta entra no Slice 1+."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from aether.shared.types import AetherResponse


class IOrchestrator(Protocol):
    """Recebe input do servidor, coordena módulos, retorna resposta da Aether."""

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
    ) -> AetherResponse: ...
