"""Implementação concreta do Orchestrator: coordena identity + cognition + memory por turno."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from aether.cognition.base import CognitionInput, ICognitiveEngine
from aether.cognition.tools import AetherTools
from aether.identity.base import IIdentity
from aether.memory.base import IMemory
from aether.memory.models import Episode
from aether.orchestrator.session import SessionManager
from aether.shared.errors import AetherError
from aether.shared.types import AetherResponse
from aether.system_control import ISystemControl
from aether.telemetry import get_logger
from aether.telemetry.audit import AuditLogger

logger = get_logger(__name__)


class OrchestratorError(AetherError):
    """Falha no orquestrador."""

    code = "aether.orchestrator.error"


class Orchestrator:
    """Recebe input do servidor, coordena módulos, retorna resposta da Aether.

    Slice 2: orquestra tool use do Gemini integrando com SystemControl e AuditLogger.
    """

    def __init__(
        self,
        identity: IIdentity,
        cognition: ICognitiveEngine,
        memory: IMemory,
        sessions: SessionManager,
        system_control: ISystemControl,
        audit_logger: AuditLogger,
        *,
        cognitive_engine_name: str = "gemini",
    ) -> None:
        self._identity = identity
        self._cognition = cognition
        self._memory = memory
        self._sessions = sessions
        self._system_control = system_control
        self._audit_logger = audit_logger
        self._engine_name = cognitive_engine_name

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
    ) -> AetherResponse:
        started_at_ms = _now_ms()
        session = self._sessions.get_or_create(session_id)
        register = self._identity.detect_register(text)
        system_prompt = self._identity.build_system_prompt(register)
        history_before = session.get_history()

        # Configura as ferramentas de sistema para o Gemini
        tools = AetherTools(
            system_control=self._system_control,
            audit_logger=self._audit_logger,
            on_status_change=on_status_change,
            cognitive_engine=self._engine_name,
        )
        available_tools = [
            tools.open_app,
            tools.close_app,
            tools.open_url,
            tools.open_file,
            tools.list_windows,
            tools.focus_window,
            tools.close_window,
            tools.switch_desktop,
        ]

        cog_input = CognitionInput(
            text=text,
            system_prompt=system_prompt,
            history=history_before,
            available_tools=available_tools,
        )
        cog_output = await self._cognition.process(cog_input)
        response_text = cog_output.text or ""

        session.add_turn("user", text)
        session.add_turn("model", response_text)

        latency_ms = _now_ms() - started_at_ms
        tokens_used = (
            cog_output.usage.input_tokens + cog_output.usage.output_tokens
            if cog_output.usage
            else None
        )
        episode = Episode(
            id=str(uuid.uuid4()),
            session_id=session_id,
            timestamp=_now_ms(),
            cognitive_engine=self._engine_name,
            input_modality="text",
            user_input=text,
            aether_response=response_text,
            tokens_used=tokens_used,
            latency_ms=latency_ms,
        )
        await self._memory.record_episode(episode)

        logger.info(
            "turn_handled",
            session_id=session_id,
            register=register,
            latency_ms=latency_ms,
            tokens_used=tokens_used,
        )
        return AetherResponse(text=response_text, register_=register)


def _now_ms() -> int:
    return int(time.time() * 1000)
