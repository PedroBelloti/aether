"""Handlers de eventos Socket.IO.

Slice 1: delega `user:message` pro Orchestrator. Orchestrator coordena
identity + cognition (Gemini) + memory.
"""

from __future__ import annotations

from typing import Any

import socketio
from pydantic import ValidationError

from aether.orchestrator.base import IOrchestrator
from aether.shared.errors import AetherError
from aether.shared.types import (
    AetherStatus,
    SystemError,
    UserMessage,
)
from aether.telemetry import get_logger

logger = get_logger(__name__)

# Fallback quando o cliente não manda session_id (Slice 1: usa sid do Socket.IO).
_DEFAULT_SESSION_PREFIX = "sio:"


def register_handlers(sio: socketio.AsyncServer, orchestrator: IOrchestrator) -> None:
    """Registra os handlers de eventos no servidor Socket.IO, delegando ao Orchestrator."""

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

        from typing import cast

        from aether.shared.types import StatusKind

        logger.debug("user_message_received", sid=sid, text_len=len(msg.text))
        await sio.emit("aether:status", AetherStatus(status="thinking").to_wire(), to=sid)

        async def on_status_change(status_str: str) -> None:
            await sio.emit(
                "aether:status",
                AetherStatus(status=cast(StatusKind, status_str)).to_wire(),
                to=sid,
            )

        session_id = msg.session_id or f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            response = await orchestrator.handle_user_message(
                msg.text, session_id, on_status_change=on_status_change
            )
        except AetherError as exc:
            logger.error("orchestrator_error", sid=sid, code=exc.code, error=str(exc))
            error = SystemError(code=exc.code, message=str(exc))
            await sio.emit("system:error", error.to_wire(), to=sid)
            await sio.emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
            return
        except Exception as exc:
            # Falha inesperada — não vaza stacktrace pro frontend.
            logger.exception("orchestrator_unexpected_error", sid=sid, error=str(exc))
            error = SystemError(
                code="aether.unknown", message="Erro inesperado no servidor."
            )
            await sio.emit("system:error", error.to_wire(), to=sid)
            await sio.emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
            return

        await sio.emit("aether:response", response.to_wire(), to=sid)
        await sio.emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
