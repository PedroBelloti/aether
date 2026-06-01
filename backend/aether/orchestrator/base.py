"""Interface do Orchestrator. Implementação concreta entra no Slice 1+.

Fase 1 estende com 4 handlers do canal de voz. O Orchestrator é dono da
`LiveSession` (lazy, idle-timeout) e roteia eventos do stream Gemini Live
pros callbacks `on_response_chunk`/`on_response_end` — que o handler Socket.IO
usa pra emitir `audio:response_chunk`/`audio:response_end` pro frontend.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from aether.shared.types import AetherResponse, AudioResponseEnd, AudioStart, GestureDetected


class IOrchestrator(Protocol):
    """Recebe input do servidor, coordena módulos, retorna resposta da Aether."""

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
        on_confirm: Callable[[str], Awaitable[bool]] | None = None,
    ) -> AetherResponse: ...

    # ---- Canal de voz (Fase 1) ----

    async def handle_audio_start(
        self,
        session_id: str,
        audio_start: AudioStart,
        on_response_chunk: Callable[[bytes], Awaitable[None]],
        on_response_end: Callable[[AudioResponseEnd], Awaitable[None]],
    ) -> None:
        """Inicia (ou reusa) sessão Live para `session_id`. Lazy: abre WS na primeira chamada."""
        ...

    async def handle_audio_chunk(self, session_id: str, data: bytes) -> None:
        """Encaminha um chunk PCM do mic do usuário pro Gemini Live."""
        ...

    async def handle_audio_interrupt(self, session_id: str) -> None:
        """Barge-in: usuário cortou a fala da Aether."""
        ...

    async def handle_audio_close(self, session_id: str) -> None:
        """Encerra a sessão Live (disconnect do Socket.IO ou idle-timeout)."""
        ...

    async def handle_gesture(self, session_id: str, gesture: GestureDetected) -> None:
        """Roteia um gesto (Fase 2) pra ação — o N1 dos gestos."""
        ...