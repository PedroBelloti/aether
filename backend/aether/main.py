"""Entry point do backend: composition root + uvicorn.

Uso: `uv run python -m aether.main`
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from aether.cognition.llm_client import LLMClient
from aether.identity.persona import Persona
from aether.intent_router import ALL_RULES, IntentRouter
from aether.memory.memory import Memory
from aether.memory.sqlite_store import SqliteStore
from aether.orchestrator.orchestrator import Orchestrator
from aether.orchestrator.session import SessionManager
from aether.server import build_asgi_app
from aether.shared.config import Settings, get_settings
from aether.shared.errors import ConfigError
from aether.system_control import LinuxSystemControl
from aether.telemetry import AuditLogger, get_logger, setup_logging


def _build_components(settings: Settings) -> tuple[SqliteStore, Memory, Orchestrator]:
    """Constrói módulos sincronamente (sem IO ainda; o connect vem no lifespan)."""
    if not settings.google_api_key:
        raise ConfigError(
            "GOOGLE_API_KEY ausente em .env — necessário a partir do Slice 1.",
            code="aether.config.missing_api_key",
        )

    store = SqliteStore(settings.data_dir / "aether.db")
    memory = Memory(store)
    persona = Persona()
    llm = LLMClient(api_key=settings.google_api_key, model=settings.gemini_model)
    sessions = SessionManager()
    sys_control = LinuxSystemControl()
    audit = AuditLogger(store)
    intent_router = IntentRouter(ALL_RULES)
    orchestrator = Orchestrator(
        identity=persona,
        cognition=llm,
        memory=memory,
        sessions=sessions,
        system_control=sys_control,
        audit_logger=audit,
        intent_router=intent_router,
    )
    return store, memory, orchestrator


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    logger = get_logger(__name__)
    logger.info(
        "backend_starting",
        host=settings.backend_host,
        port=settings.backend_port,
        log_level=settings.log_level,
        model=settings.gemini_model,
    )

    store, memory, orchestrator = _build_components(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await store.connect()
        # Seed inicial só insere se a tabela `facts` estiver vazia (idempotente).
        await memory.ensure_seed()
        try:
            yield
        finally:
            await store.disconnect()

    app = build_asgi_app(orchestrator, memory, lifespan=lifespan)

    # `log_config=None` deixa o structlog cuidar dos logs sem o uvicorn reconfigurar.
    uvicorn.run(
        app,
        host=settings.backend_host,
        port=settings.backend_port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()
