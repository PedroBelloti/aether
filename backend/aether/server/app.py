"""Constrói a aplicação ASGI (FastAPI HTTP + Socket.IO WS)."""

from __future__ import annotations

from typing import Any

import socketio
from fastapi import FastAPI

from aether import __version__
from aether.server.handlers import register_handlers
from aether.telemetry import get_logger

logger = get_logger(__name__)


def build_asgi_app() -> Any:
    """Monta a ASGIApp completa (FastAPI + Socket.IO) pronta pro uvicorn.

    Atendemos apenas localhost no Slice 0, então CORS aberto é aceitável.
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
    )

    @fastapi_app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    register_handlers(sio)

    logger.info("server_built", version=__version__)

    return socketio.ASGIApp(sio, other_asgi_app=fastapi_app, socketio_path="/socket.io")
