"""Interface do Orchestrator. Implementação concreta entra no Slice 1+."""

from __future__ import annotations

from typing import Protocol

from aether.shared.types import AetherResponse, ModeName


class IOrchestrator(Protocol):
    """Recebe input do servidor, coordena módulos, retorna resposta da Aether."""

    async def handle_user_message(self, text: str, session_id: str) -> AetherResponse: ...

    async def set_mode(self, mode_name: ModeName) -> None: ...

    def get_active_mode(self) -> ModeName: ...
