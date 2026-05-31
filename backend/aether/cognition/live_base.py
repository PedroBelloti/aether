"""Interface do canal Live (Gemini Live Audio, Fase 1+).

Por que separado de `base.py`:
- `ICognitiveEngine.process()` é stateless e síncrono no sentido "uma chamada,
  uma resposta". Gemini Live é WS persistente bidirecional com streaming —
  forçar tudo num único `process()` distorce a interface.
- A porta de troca futura prevista em ARCHITECTURE §6.3 fica preservada via
  Protocol; só que aqui o contrato é "abre sessão, emite eventos, fecha".

Tipos de evento (`LiveEvent`) são uma union plana — o Orchestrator usa
`isinstance` pra rotear. Não é discriminada por campo porque cada classe já
carrega semântica distinta (áudio bruto, texto, tool_call, fim de turno).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict


class LiveAudioOut(BaseModel):
    """Chunk PCM gerado pelo modelo (24 kHz mono s16le, ARCHITECTURE §6.3)."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    data: bytes


class LiveTranscriptDelta(BaseModel):
    """Pedaço do transcript do turno.

    `source='input'` é o que o Gemini transcreveu do áudio do usuário (ASR);
    `source='output'` é o transcript da fala da Aether (gerado junto do áudio
    quando `output_audio_transcription=True` no config da sessão).
    """

    text: str
    source: Literal["input", "output"]


class LiveToolCall(BaseModel):
    """Tool call emitida pelo modelo no stream Live.

    `id` precisa voltar no `send_tool_response` pra fechar o ciclo no WS.
    """

    id: str
    name: str
    args: dict[str, Any]


class LiveTurnComplete(BaseModel):
    """Marcador de fim de turno do modelo — Orchestrator persiste o Episode aqui."""


LiveEvent = LiveAudioOut | LiveTranscriptDelta | LiveToolCall | LiveTurnComplete


class LiveSession(Protocol):
    """Handle aberto de uma conversa Live. Vive entre PTTs (idle-timeout fecha)."""

    session_id: str

    async def send_audio_chunk(self, data: bytes) -> None:
        """Envia PCM 16 kHz mono s16le pro modelo."""
        ...

    async def send_tool_response(
        self, call_id: str, name: str, response: dict[str, Any]
    ) -> None:
        """Devolve resultado de uma `LiveToolCall` pro modelo continuar.

        `name` é obrigatório porque o `FunctionResponse` do SDK não aceita só
        o `id` — exige a função que produziu o resultado.
        """
        ...

    async def send_interrupt(self) -> None:
        """Sinaliza barge-in — modelo deve parar de falar imediatamente."""
        ...

    async def aclose(self) -> None:
        """Fecha o WS. Idempotente."""
        ...

    def events(self) -> AsyncIterator[LiveEvent]:
        """Stream de eventos do servidor. Termina quando a sessão fecha."""
        ...


class ILiveAudioEngine(Protocol):
    """Provedor de sessões Live. Implementação concreta: `LiveAudioClient` (Gemini)."""

    async def open_session(
        self,
        *,
        session_id: str,
        system_prompt: str,
        available_tools: list[Any],
    ) -> LiveSession:
        """Abre WS pro modelo Live com prompt e tools já injetados."""
        ...
