"""Constrói a aplicação ASGI (FastAPI HTTP + Socket.IO WS).

Composition root vive em `aether.main` — ele injeta o Orchestrator e o lifespan
(que gerencia recursos async como a conexão SQLite).
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

import socketio
from fastapi import FastAPI

from aether import __version__
from aether.memory.base import IMemory
from aether.orchestrator.base import IOrchestrator
from aether.server.handlers import register_handlers
from aether.telemetry import AuditLogger, MetricsLogger, get_logger

logger = get_logger(__name__)

Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def build_asgi_app(
    orchestrator: IOrchestrator,
    memory: IMemory,
    metrics_logger: MetricsLogger,
    audit_logger: AuditLogger,
    *,
    lifespan: Lifespan | None = None,
) -> Any:
    """Monta a ASGIApp completa (FastAPI + Socket.IO) pronta pro uvicorn.

    Atendemos apenas localhost no Slice 0/1, então CORS aberto é aceitável.
    Quando expor além de 127.0.0.1, restringir explicitamente.
    """
    sio = socketio.AsyncServer(
        async_mode="asgi",
        cors_allowed_origins="*",
        logger=False,
        engineio_logger=False,
    )

    fastapi_app = FastAPI(
        title="Aether Backend",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )

    @fastapi_app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    register_handlers(sio, orchestrator, memory, metrics_logger, audit_logger)

    logger.info("server_built", version=__version__)

    return socketio.ASGIApp(sio, other_asgi_app=fastapi_app, socketio_path="/socket.io")


__all__ = ["Lifespan", "build_asgi_app"]
