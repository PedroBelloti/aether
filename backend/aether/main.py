"""Entry point do backend: composition root + uvicorn.

Uso: `uv run python -m aether.main`
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from aether.cognition.live_audio_client import LiveAudioClient
from aether.cognition.llm_client import LLMClient
from aether.identity.persona import Persona
from aether.intent_router import ALL_RULES, IntentRouter, LLMClassifier
from aether.memory.memory import Memory
from aether.memory.sqlite_store import SqliteStore
from aether.orchestrator.orchestrator import Orchestrator
from aether.orchestrator.session import SessionManager
from aether.server import build_asgi_app
from aether.shared.config import Settings, get_settings
from aether.shared.errors import ConfigError
from aether.system_control import LinuxSystemControl
from aether.telemetry import AuditLogger, MetricsLogger, get_logger, setup_logging
from aether.web_agent import IWebAgent, PlaywrightWebAgent


def _build_components(
    settings: Settings,
) -> tuple[SqliteStore, Memory, MetricsLogger, AuditLogger, IWebAgent | None, Orchestrator]:
    """Constrói módulos sincronamente (sem IO ainda; o connect vem no lifespan)."""
    if not settings.google_api_key:
        raise ConfigError(
            "GOOGLE_API_KEY ausente em .env — necessário a partir do Slice 1.",
            code="aether.config.missing_api_key",
        )

    store = SqliteStore(settings.data_dir / "aether.db")
    memory = Memory(store)
    persona = Persona()
    llm = LLMClient(
        api_key=settings.google_api_key,
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_timeout_seconds,
    )
    live = LiveAudioClient(
        api_key=settings.google_api_key,
        model=settings.gemini_live_model,
        idle_timeout_seconds=settings.gemini_live_idle_timeout_seconds,
        input_sample_rate=settings.audio_input_sample_rate,
    )
    sessions = SessionManager()
    sys_control = LinuxSystemControl()
    audit = AuditLogger(store)
    metrics = MetricsLogger(store)
    classifier = LLMClassifier(
        api_key=settings.google_api_key,
        model=settings.gemini_classifier_model,
        threshold=settings.gemini_classifier_threshold,
        timeout_seconds=settings.gemini_classifier_timeout_seconds,
    )
    intent_router = IntentRouter(ALL_RULES, llm_classifier=classifier)
    # Web Agent (Fase 3): só instancia quando ligado — sem custo de Playwright
    # quando RUN_WEB_AGENT=false. O browser em si sobe lazy no primeiro uso.
    web_agent: IWebAgent | None = None
    if settings.run_web_agent:
        web_agent = PlaywrightWebAgent(
            headless=settings.web_agent_headless,
            idle_timeout_seconds=settings.web_agent_idle_timeout_seconds,
        )
    orchestrator = Orchestrator(
        identity=persona,
        cognition=llm,
        memory=memory,
        sessions=sessions,
        system_control=sys_control,
        audit_logger=audit,
        intent_router=intent_router,
        metrics_logger=metrics,
        tomtom_api_key=settings.tomtom_api_key,
        live_cognition=live,
        web_agent=web_agent,
    )
    return store, memory, metrics, audit, web_agent, orchestrator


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
        live_model=settings.gemini_live_model,
    )

    store, memory, metrics, audit, web_agent, orchestrator = _build_components(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await store.connect()
        # Seed inicial só insere se a tabela `facts` estiver vazia (idempotente).
        await memory.ensure_seed()
        try:
            yield
        finally:
            # Fecha o browser do Web Agent (se subiu) antes do banco.
            if web_agent is not None:
                await web_agent.aclose()
            await store.disconnect()

    app = build_asgi_app(orchestrator, memory, metrics, audit, lifespan=lifespan)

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
