"""Handlers de eventos Socket.IO.

Slice 0: resposta hardcoded `"Aether ouvindo."`. Sem Orchestrator nem LLM.
Slice 1+ vai injetar um `IOrchestrator` aqui e delegar `handle_user_message`.
"""

from __future__ import annotations

from typing import Any

import socketio
from pydantic import ValidationError

from aether.shared.types import (
    AetherResponse,
    AetherStatus,
    SystemError,
    UserMessage,
)
from aether.telemetry import get_logger

logger = get_logger(__name__)

_HARDCODED_RESPONSE = "Aether ouvindo."


def register_handlers(sio: socketio.AsyncServer) -> None:
    """Registra os handlers de eventos no servidor Socket.IO."""

    @sio.event
    async def connect(sid: str, environ: dict[str, Any]) -> None:
        logger.info("client_connected", sid=sid)

    @sio.event
    async def disconnect(sid: str) -> None:
        logger.info("client_disconnected", sid=sid)

    @sio.on("user:message")
    async def on_user_message(sid: str, data: Any) -> None:
        try:
            msg = UserMessage.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_user_message", sid=sid, errors=exc.errors())
            error = SystemError(code="aether.payload.invalid", message="Payload inválido.")
            await sio.emit("system:error", error.to_wire(), to=sid)
            return

        logger.debug("user_message_received", sid=sid, text_len=len(msg.text))

        await sio.emit("aether:status", AetherStatus(status="thinking").to_wire(), to=sid)

        # Slice 0: resposta fixa. Slice 1 substitui por Orchestrator.handle_user_message.
        response = AetherResponse(text=_HARDCODED_RESPONSE)
        await sio.emit("aether:response", response.to_wire(), to=sid)
        await sio.emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
