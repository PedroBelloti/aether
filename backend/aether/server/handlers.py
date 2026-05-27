"""Handlers de eventos Socket.IO.

Slice 1: delega `user:message` pro Orchestrator (identity + cognition + memory).
Slice 4: handler `system:query` lê facts e busca episodes diretamente pela
Memory (não passa pelo Orchestrator — é leitura pura, sem turno de conversa).
"""

from __future__ import annotations

from typing import Any

import socketio
from pydantic import ValidationError

from aether.memory.base import IMemory
from aether.orchestrator.base import IOrchestrator
from aether.shared.errors import AetherError
from aether.shared.types import (
    AetherStatus,
    SystemError,
    SystemQuery,
    SystemQueryResult,
    UserMessage,
)
from aether.telemetry import get_logger

logger = get_logger(__name__)

# Fallback quando o cliente não manda session_id (Slice 1: usa sid do Socket.IO).
_DEFAULT_SESSION_PREFIX = "sio:"

_RECALL_DEFAULT_LIMIT = 5
_RECALL_MAX_LIMIT = 50


def register_handlers(
    sio: socketio.AsyncServer,
    orchestrator: IOrchestrator,
    memory: IMemory,
) -> None:
    """Registra os handlers de eventos no servidor Socket.IO.

    `orchestrator` cuida do turno conversacional; `memory` é injetada
    diretamente pro handler de `system:query` (leitura sem turno)."""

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

    @sio.on("system:query")
    async def on_system_query(sid: str, data: Any) -> None:
        try:
            query = SystemQuery.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_system_query", sid=sid, errors=exc.errors())
            error = SystemError(
                code="aether.payload.invalid", message="Payload de system:query inválido."
            )
            await sio.emit("system:error", error.to_wire(), to=sid)
            return

        try:
            if query.type == "facts":
                facts = await memory.get_facts()
                payload: list[dict[str, object]] = [
                    {
                        "key": f.key,
                        "value": f.value,
                        "category": f.category,
                        "updated_at": f.updated_at,
                    }
                    for f in facts
                ]
            else:  # "recall"
                query_text = query.params.get("query", "").strip()
                limit = _parse_limit(query.params.get("limit"))
                episodes = await memory.search_episodes(query_text, limit=limit)
                payload = [
                    {
                        "id": e.id,
                        "timestamp": e.timestamp,
                        "user_input": e.user_input,
                        "aether_response": e.aether_response,
                        "snippet": e.snippet,
                    }
                    for e in episodes
                ]
        except Exception as exc:
            logger.exception("system_query_failed", sid=sid, type=query.type, error=str(exc))
            error = SystemError(
                code="aether.query.failed",
                message="Falha ao consultar a memória.",
            )
            await sio.emit("system:error", error.to_wire(), to=sid)
            return

        result = SystemQueryResult(type=query.type, data=payload)
        await sio.emit("system:query_result", result.to_wire(), to=sid)


def _parse_limit(raw: str | None) -> int:
    """Clamp do `limit` enviado pelo frontend pra [1, _RECALL_MAX_LIMIT]."""
    if raw is None:
        return _RECALL_DEFAULT_LIMIT
    try:
        n = int(raw)
    except ValueError:
        return _RECALL_DEFAULT_LIMIT
    return max(1, min(_RECALL_MAX_LIMIT, n))
