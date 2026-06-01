"""Handlers de eventos Socket.IO.

Slice 1: delega `user:message` pro Orchestrator (identity + cognition + memory).
Slice 4: handler `system:query` (facts/recall) lê da Memory direto.
Slice 5: system:query estende pra metrics + audit_recent (lê da Telemetry).
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import socketio
from pydantic import ValidationError

from aether.memory.base import IMemory
from aether.orchestrator.base import IOrchestrator
from aether.shared.errors import AetherError
from aether.shared.types import (
    AetherStatus,
    AudioInterrupt,
    AudioResponseEnd,
    AudioStart,
    GestureDetected,
    SystemError,
    SystemQuery,
    SystemQueryResult,
    UserMessage,
    WebConfirmRequest,
    WebConfirmResponse,
)
from aether.telemetry import AuditLogger, MetricsLogger, get_logger

logger = get_logger(__name__)

# Fallback quando o cliente não manda session_id (Slice 1: usa sid do Socket.IO).
_DEFAULT_SESSION_PREFIX = "sio:"

_RECALL_DEFAULT_LIMIT = 5
_RECALL_MAX_LIMIT = 50
_AUDIT_DEFAULT_LIMIT = 10
_AUDIT_MAX_LIMIT = 100

# Confirmação de ação de escrita do web agent (Fase 3): quanto esperamos a
# resposta do usuário antes de negar por timeout. Generoso — ele pode estar lendo.
_WEB_CONFIRM_TIMEOUT_S = 120.0


def register_handlers(
    sio: socketio.AsyncServer,
    orchestrator: IOrchestrator,
    memory: IMemory,
    metrics_logger: MetricsLogger,
    audit_logger: AuditLogger,
) -> None:
    """Registra os handlers de eventos no servidor Socket.IO.

    `orchestrator` cuida do turno conversacional; `memory`/`metrics_logger`/
    `audit_logger` são injetados pra leitura sem turno via `system:query`."""

    # Confirmações de escrita do web agent (Fase 3) pendentes, por request_id.
    # O turno aguarda a Future; `web:confirm_response` a resolve. Vive no escopo
    # do register_handlers — compartilhado entre o emit (no turno) e o handler.
    pending_confirms: dict[str, asyncio.Future[bool]] = {}

    async def _emit(event_name: str, payload: dict[str, object], to: str) -> None:
        """Emit defensivo: cliente pode ter desconectado no meio do turno.
        Loga warning e segue — não propaga exceção pro handler."""
        try:
            await sio.emit(event_name, payload, to=to)
        except Exception as exc:
            # `event_name` em vez de `event` pra não colidir com o slot positional
            # `event` que o structlog reserva pra mensagem principal do log.
            logger.warning("emit_failed", emitted=event_name, to=to, error=str(exc))

    async def _emit_bytes(event_name: str, payload: bytes, to: str) -> None:
        """Variante binária — usada pra `audio:response_chunk` (PCM cru)."""
        try:
            await sio.emit(event_name, payload, to=to)
        except Exception as exc:
            logger.debug("emit_bytes_failed", emitted=event_name, to=to, error=str(exc))

    @sio.event
    async def connect(sid: str, environ: dict[str, Any]) -> None:
        logger.info("client_connected", sid=sid)

    @sio.event
    async def disconnect(sid: str) -> None:
        logger.info("client_disconnected", sid=sid)
        # Fecha sessão Live se o cliente sumiu no meio de um turno de voz.
        session_id = f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            await orchestrator.handle_audio_close(session_id)
        except Exception as exc:
            logger.debug("audio_close_on_disconnect_failed", sid=sid, error=str(exc))

    @sio.on("user:message")
    async def on_user_message(sid: str, data: Any) -> None:
        try:
            msg = UserMessage.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_user_message", sid=sid, errors=exc.errors())
            error = SystemError(code="aether.payload.invalid", message="Payload inválido.")
            await _emit("system:error", error.to_wire(), to=sid)
            return

        from typing import cast

        from aether.shared.types import StatusKind

        logger.debug("user_message_received", sid=sid, text_len=len(msg.text))
        await _emit("aether:status", AetherStatus(status="thinking").to_wire(), to=sid)

        async def on_status_change(status_str: str) -> None:
            await _emit(
                "aether:status",
                AetherStatus(status=cast(StatusKind, status_str)).to_wire(),
                to=sid,
            )

        async def on_confirm(description: str) -> bool:
            """Pede OK ao usuário pra uma ação de escrita do web agent e espera.

            Emite `web:confirm_request` e bloqueia o turno numa Future até o
            `web:confirm_response` casar o `request_id` — ou negar por timeout."""
            request_id = uuid.uuid4().hex
            loop = asyncio.get_running_loop()
            fut: asyncio.Future[bool] = loop.create_future()
            pending_confirms[request_id] = fut
            await _emit(
                "web:confirm_request",
                WebConfirmRequest(request_id=request_id, description=description).to_wire(),
                to=sid,
            )
            try:
                return await asyncio.wait_for(fut, timeout=_WEB_CONFIRM_TIMEOUT_S)
            except TimeoutError:
                logger.info("web_confirm_timeout", sid=sid, request_id=request_id)
                return False
            finally:
                pending_confirms.pop(request_id, None)

        session_id = msg.session_id or f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            response = await orchestrator.handle_user_message(
                msg.text,
                session_id,
                on_status_change=on_status_change,
                on_confirm=on_confirm,
            )
        except AetherError as exc:
            logger.error("orchestrator_error", sid=sid, code=exc.code, error=str(exc))
            error = SystemError(code=exc.code, message=str(exc))
            await _emit("system:error", error.to_wire(), to=sid)
            await _emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
            return
        except Exception as exc:
            # Falha inesperada — não vaza stacktrace pro frontend.
            logger.exception("orchestrator_unexpected_error", sid=sid, error=str(exc))
            error = SystemError(
                code="aether.unknown", message="Erro inesperado no servidor."
            )
            await _emit("system:error", error.to_wire(), to=sid)
            await _emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)
            return

        await _emit("aether:response", response.to_wire(), to=sid)
        await _emit("aether:status", AetherStatus(status="idle").to_wire(), to=sid)

    @sio.on("audio:start")
    async def on_audio_start(sid: str, data: Any) -> None:
        try:
            payload = AudioStart.model_validate(data or {})
        except ValidationError as exc:
            logger.warning("invalid_audio_start", sid=sid, errors=exc.errors())
            error = SystemError(
                code="aether.payload.invalid", message="Payload de audio:start inválido."
            )
            await _emit("system:error", error.to_wire(), to=sid)
            return

        session_id = payload.session_id or f"{_DEFAULT_SESSION_PREFIX}{sid}"

        async def on_response_chunk(chunk: bytes) -> None:
            # Bytes binários trafegam direto pelo Socket.IO — sem envelope JSON.
            await _emit_bytes("audio:response_chunk", chunk, to=sid)

        async def on_response_end(end: AudioResponseEnd) -> None:
            await _emit("audio:response_end", end.to_wire(), to=sid)

        try:
            await orchestrator.handle_audio_start(
                session_id, payload, on_response_chunk, on_response_end
            )
        except AetherError as exc:
            logger.error("audio_start_failed", sid=sid, code=exc.code, error=str(exc))
            error = SystemError(code=exc.code, message=str(exc))
            await _emit("system:error", error.to_wire(), to=sid)
            return
        except Exception as exc:
            logger.exception("audio_start_unexpected", sid=sid, error=str(exc))
            error = SystemError(
                code="aether.unknown", message="Erro inesperado ao iniciar canal de voz."
            )
            await _emit("system:error", error.to_wire(), to=sid)
            return
        # Backend handshake completo: WS Gemini Live aberto, callbacks ligados.
        # Cliente pode começar a enviar `audio:chunk` agora sem race.
        await _emit("audio:started", {}, to=sid)

    @sio.on("audio:chunk")
    async def on_audio_chunk(sid: str, data: Any) -> None:
        # Socket.IO entrega bytes binários direto. Pydantic não entra aqui —
        # validação é estrutural (tipo).
        if not isinstance(data, bytes | bytearray):
            logger.warning("audio_chunk_wrong_type", sid=sid, type=type(data).__name__)
            return
        session_id = f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            await orchestrator.handle_audio_chunk(session_id, bytes(data))
        except Exception as exc:
            logger.debug("audio_chunk_handler_failed", sid=sid, error=str(exc))

    @sio.on("audio:interrupt")
    async def on_audio_interrupt(sid: str, data: Any) -> None:
        # Payload vazio na convenção atual, mas validamos pra falhar barulhento
        # caso alguém comece a mandar lixo no canal.
        try:
            AudioInterrupt.model_validate(data or {})
        except ValidationError as exc:
            logger.warning("invalid_audio_interrupt", sid=sid, errors=exc.errors())
            return
        session_id = f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            await orchestrator.handle_audio_interrupt(session_id)
        except Exception as exc:
            logger.debug("audio_interrupt_handler_failed", sid=sid, error=str(exc))

    @sio.on("gesture:detected")
    async def on_gesture_detected(sid: str, data: Any) -> None:
        try:
            payload = GestureDetected.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_gesture_detected", sid=sid, errors=exc.errors())
            return
        session_id = f"{_DEFAULT_SESSION_PREFIX}{sid}"
        try:
            await orchestrator.handle_gesture(session_id, payload)
        except Exception as exc:
            logger.debug("gesture_handler_failed", sid=sid, error=str(exc))

    @sio.on("web:confirm_response")
    async def on_web_confirm_response(sid: str, data: Any) -> None:
        try:
            payload = WebConfirmResponse.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_web_confirm_response", sid=sid, errors=exc.errors())
            return
        fut = pending_confirms.get(payload.request_id)
        if fut is not None and not fut.done():
            fut.set_result(payload.approved)
        else:
            # Resposta tardia (timeout já negou) ou request_id desconhecido.
            logger.debug("web_confirm_response_stale", sid=sid, request_id=payload.request_id)

    @sio.on("system:query")
    async def on_system_query(sid: str, data: Any) -> None:
        try:
            query = SystemQuery.model_validate(data)
        except ValidationError as exc:
            logger.warning("invalid_system_query", sid=sid, errors=exc.errors())
            error = SystemError(
                code="aether.payload.invalid", message="Payload de system:query inválido."
            )
            await _emit("system:error", error.to_wire(), to=sid)
            return

        try:
            payload = await _dispatch_query(
                query, memory=memory, metrics_logger=metrics_logger, audit_logger=audit_logger
            )
        except Exception as exc:
            logger.exception("system_query_failed", sid=sid, type=query.type, error=str(exc))
            error = SystemError(
                code="aether.query.failed",
                message="Falha ao consultar a memória.",
            )
            await _emit("system:error", error.to_wire(), to=sid)
            return

        result = SystemQueryResult(type=query.type, data=payload)
        await _emit("system:query_result", result.to_wire(), to=sid)


async def _dispatch_query(
    query: SystemQuery,
    *,
    memory: IMemory,
    metrics_logger: MetricsLogger,
    audit_logger: AuditLogger,
) -> list[dict[str, object]]:
    if query.type == "facts":
        facts = await memory.get_facts()
        return [
            {
                "key": f.key,
                "value": f.value,
                "category": f.category,
                "updated_at": f.updated_at,
            }
            for f in facts
        ]
    if query.type == "recall":
        query_text = query.params.get("query", "").strip()
        limit = _clamp_limit(
            query.params.get("limit"), default=_RECALL_DEFAULT_LIMIT, ceiling=_RECALL_MAX_LIMIT
        )
        episodes = await memory.search_episodes(query_text, limit=limit)
        return [
            {
                "id": e.id,
                "timestamp": e.timestamp,
                "user_input": e.user_input,
                "aether_response": e.aether_response,
                "snippet": e.snippet,
            }
            for e in episodes
        ]
    if query.type == "metrics":
        summary = await metrics_logger.fetch_summary()
        return [
            {
                "name": m.name,
                "type": m.type,
                "count": m.count,
                "total": m.total,
                "avg": m.avg,
                "min": m.min,
                "max": m.max,
            }
            for m in summary
        ]
    # "audit_recent"
    limit = _clamp_limit(
        query.params.get("limit"), default=_AUDIT_DEFAULT_LIMIT, ceiling=_AUDIT_MAX_LIMIT
    )
    entries = await audit_logger.fetch_recent(limit=limit)
    return [
        {
            "timestamp": e.timestamp,
            "action_type": e.action_type,
            "target": e.target,
            "params": e.params,
            "success": e.success,
            "triggered_by": e.triggered_by,
            "cognitive_engine": e.cognitive_engine,
            "duration_ms": e.duration_ms,
        }
        for e in entries
    ]


def _clamp_limit(raw: str | None, *, default: int, ceiling: int) -> int:
    if raw is None:
        return default
    try:
        n = int(raw)
    except ValueError:
        return default
    return max(1, min(ceiling, n))
