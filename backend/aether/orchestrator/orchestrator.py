"""Orchestrator: coordena identity + cognition + memory + intent_router por turno.

Slice 3: o IntentRouter Nível 2 roda antes da Cognition. Quando a melhor regra
passa do threshold (0.85), o Orchestrator chama o SystemControl direto — zero
tokens, latência baixa, intent_type cravado no episode. Quando escala, segue o
fluxo Gemini com tool calling do Slice 2 sem nenhuma alteração.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from aether.cognition.base import CognitionInput, ICognitiveEngine
from aether.cognition.llm_client import LLMClientTimeout
from aether.cognition.tools import AetherTools
from aether.identity.base import IIdentity
from aether.intent_router import (
    ActionSpec,
    CloseAppAction,
    FocusWindowAction,
    IntentRouter,
    ListWindowsAction,
    OpenAppAction,
    OpenUrlAction,
    ShortcutHit,
    SwitchDesktopAction,
)
from aether.memory.base import IMemory
from aether.memory.models import Episode
from aether.orchestrator.session import Session, SessionManager
from aether.shared.errors import AetherError
from aether.shared.types import AetherResponse, Register
from aether.system_control import ISystemControl
from aether.telemetry import MetricsLogger, get_logger
from aether.telemetry.audit import AuditLogger

logger = get_logger(__name__)


class OrchestratorError(AetherError):
    """Falha no orquestrador."""

    code = "aether.orchestrator.error"


class Orchestrator:
    """Coordena todos os módulos por turno de conversa.

    Slice 3: roda IntentRouter N2 antes da Cognition. Hit ≥ threshold dispara
    SystemControl direto. Miss segue pro motor Gemini com tool calling.
    """

    def __init__(
        self,
        identity: IIdentity,
        cognition: ICognitiveEngine,
        memory: IMemory,
        sessions: SessionManager,
        system_control: ISystemControl,
        audit_logger: AuditLogger,
        intent_router: IntentRouter,
        metrics_logger: MetricsLogger,
        *,
        cognitive_engine_name: str = "gemini",
        tomtom_api_key: str | None = None,
    ) -> None:
        self._identity = identity
        self._cognition = cognition
        self._memory = memory
        self._sessions = sessions
        self._system_control = system_control
        self._audit_logger = audit_logger
        self._intent_router = intent_router
        self._metrics_logger = metrics_logger
        self._engine_name = cognitive_engine_name
        self._tomtom_api_key = tomtom_api_key

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
    ) -> AetherResponse:
        started_at_ms = _now_ms()
        session = self._sessions.get_or_create(session_id)
        register = self._identity.detect_register(text)

        decision = await self._intent_router.classify(text)
        if isinstance(decision, ShortcutHit):
            return await self._handle_shortcut(
                decision,
                text=text,
                session=session,
                session_id=session_id,
                register=register,
                started_at_ms=started_at_ms,
                on_status_change=on_status_change,
            )

        # Escalate ou input vazio segue pro motor cognitivo.
        return await self._handle_cognition(
            text=text,
            session=session,
            session_id=session_id,
            register=register,
            started_at_ms=started_at_ms,
            on_status_change=on_status_change,
        )

    async def _handle_shortcut(
        self,
        decision: ShortcutHit,
        *,
        text: str,
        session: Session,
        session_id: str,
        register: Register,
        started_at_ms: int,
        on_status_change: Callable[[str], Awaitable[None]] | None,
    ) -> AetherResponse:
        spec = decision.spec
        await _set_status(on_status_change, "executing")
        action_started_ms = _now_ms()

        # Boundary contra o SO: D-Bus pode estar caído, janela pode sumir no
        # milissegundo do foco. Falhamos elegantes — auditamos success=0 e
        # devolvemos format_error pela Identity. Nada de derrubar o servidor.
        try:
            success, summary, target, params = await self._run_action(spec)
        except Exception as exc:
            logger.warning(
                "shortcut_action_failed",
                rule=decision.match.rule_name,
                action=spec.kind,
                error=str(exc),
            )
            success = False
            summary = str(exc) or "Falha desconhecida ao executar a ação."
            target, params = _audit_fallback(spec)

        duration_ms = _now_ms() - action_started_ms
        await self._audit_logger.record_audit(
            action_type=spec.kind,
            success=success,
            triggered_by="intent_router_n2",
            target=target,
            params=params,
            cognitive_engine=self._engine_name,
            duration_ms=duration_ms,
        )
        # N2 e N3 separados em métricas — `via_classifier` distingue.
        metric_name = (
            "intent.classifier_hits" if decision.match.via_classifier else "intent.shortcut_hits"
        )
        await self._metrics_logger.increment(
            metric_name,
            tags={"rule": decision.match.rule_name, "action": spec.kind},
        )
        await _set_status(on_status_change, "idle")

        if success:
            response_text = self._identity.format_action_confirmation(summary, register)
        else:
            response_text = self._identity.format_error(summary, register)

        session.add_turn("user", text)
        session.add_turn("model", response_text)

        latency_ms = _now_ms() - started_at_ms
        episode = Episode(
            id=str(uuid.uuid4()),
            session_id=session_id,
            timestamp=_now_ms(),
            cognitive_engine=self._engine_name,
            input_modality="text",
            user_input=text,
            aether_response=response_text,
            intent_type=decision.match.rule_name,
            tokens_used=0,
            latency_ms=latency_ms,
        )
        await self._memory.record_episode(episode)

        logger.info(
            "turn_handled",
            session_id=session_id,
            register=register,
            latency_ms=latency_ms,
            tokens_used=0,
            intent_type=decision.match.rule_name,
            via="shortcut",
        )
        return AetherResponse(text=response_text, register_=register)

    async def _handle_cognition(
        self,
        *,
        text: str,
        session: Session,
        session_id: str,
        register: Register,
        started_at_ms: int,
        on_status_change: Callable[[str], Awaitable[None]] | None,
    ) -> AetherResponse:
        await self._metrics_logger.increment("intent.escalated")
        await self._metrics_logger.increment("intent.main_llm_calls")

        # Carrega os facts pra injetar no system prompt. Custo é uma SELECT
        # única no SQLite — poucos facts (<50 esperado em Fase 0).
        facts = await self._memory.get_facts()
        runtime_context = _build_runtime_context()
        system_prompt = self._identity.build_system_prompt(
            register, facts=facts, runtime_context=runtime_context
        )
        history_before = session.get_history()

        tools = AetherTools(
            system_control=self._system_control,
            audit_logger=self._audit_logger,
            memory=self._memory,
            on_status_change=on_status_change,
            cognitive_engine=self._engine_name,
            tomtom_api_key=self._tomtom_api_key,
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
            tools.remember_fact,
            tools.forget_fact,
            # Ambient Awareness (v0.7.0)
            tools.open_terminal_at,
            tools.check_network,
            tools.get_system_status,
            tools.get_weather,
            tools.show_traffic_map,
            tools.get_traffic_info,
        ]

        cog_input = CognitionInput(
            text=text,
            system_prompt=system_prompt,
            history=history_before,
            available_tools=available_tools,
        )
        try:
            cog_output = await self._cognition.process(cog_input)
        except LLMClientTimeout:
            # Captura cirúrgica antes do AetherError generico no server: o
            # timeout do Gemini quase sempre é queda de rede. Respondemos local
            # apontando os atalhos disponíveis sem chamar o LLM de novo.
            return await self._handle_network_offline(
                text=text,
                session=session,
                session_id=session_id,
                register=register,
                started_at_ms=started_at_ms,
                on_status_change=on_status_change,
            )
        response_text = cog_output.text or ""

        session.add_turn("user", text)
        session.add_turn("model", response_text)

        latency_ms = _now_ms() - started_at_ms
        tokens_used = (
            cog_output.usage.input_tokens + cog_output.usage.output_tokens
            if cog_output.usage
            else None
        )

        # Métricas LLM. As counters guardam total absoluto; o avg vem do count.
        if cog_output.usage is not None:
            await self._metrics_logger.increment(
                "llm.tokens.input",
                value=float(cog_output.usage.input_tokens),
                tags={"engine": self._engine_name},
            )
            await self._metrics_logger.increment(
                "llm.tokens.output",
                value=float(cog_output.usage.output_tokens),
                tags={"engine": self._engine_name},
            )
        await self._metrics_logger.timing(
            "llm.latency",
            value_ms=float(latency_ms),
            tags={"engine": self._engine_name},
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
            via="cognition",
        )
        return AetherResponse(text=response_text, register_=register)

    async def _handle_network_offline(
        self,
        *,
        text: str,
        session: Session,
        session_id: str,
        register: Register,
        started_at_ms: int,
        on_status_change: Callable[[str], Awaitable[None]] | None,
    ) -> AetherResponse:
        """Resposta local quando Gemini estourou timeout (provável queda de rede).

        Não rechama o LLM — só usa o Identity pra montar mensagem amigável,
        persiste o episode com tokens_used=0 e increment de uma métrica
        dedicada pra observabilidade.
        """
        await _set_status(on_status_change, "idle")
        await self._metrics_logger.increment("intent.llm_timeout")
        response_text = self._identity.format_network_offline(register)

        session.add_turn("user", text)
        session.add_turn("model", response_text)

        latency_ms = _now_ms() - started_at_ms
        episode = Episode(
            id=str(uuid.uuid4()),
            session_id=session_id,
            timestamp=_now_ms(),
            cognitive_engine=self._engine_name,
            input_modality="text",
            user_input=text,
            aether_response=response_text,
            tokens_used=0,
            latency_ms=latency_ms,
        )
        await self._memory.record_episode(episode)

        logger.warning(
            "turn_handled_offline",
            session_id=session_id,
            register=register,
            latency_ms=latency_ms,
            via="network_offline",
        )
        return AetherResponse(text=response_text, register_=register)

    async def _run_action(
        self, spec: ActionSpec
    ) -> tuple[bool, str, str, dict[str, Any]]:
        """Dispatch exaustivo. Retorna (success, summary, audit_target, audit_params).

        `list_windows` é caso especial: ISystemControl devolve uma lista, então
        montamos um ActionResult sintético com summary curto pra Identity formatar.
        """
        sc = self._system_control
        match spec:
            case OpenAppAction(name=name):
                res = await sc.open_app(name)
                return res.success, res.summary, name, {"name": name}
            case CloseAppAction(name=name):
                res = await sc.close_app(name)
                return res.success, res.summary, name, {"name": name}
            case OpenUrlAction(url=url):
                res = await sc.open_url(url)
                return res.success, res.summary, url, {"url": url}
            case FocusWindowAction(query=query):
                res = await sc.focus_window(query)
                target = query.title_contains or query.app_name or "unknown"
                return (
                    res.success,
                    res.summary,
                    target,
                    {"title_contains": query.title_contains, "app_name": query.app_name},
                )
            case ListWindowsAction():
                windows = await sc.list_windows()
                if not windows:
                    summary = "Nenhuma janela aberta."
                else:
                    listing = ", ".join(f"{w.app} ({w.title})" for w in windows)
                    summary = f"{len(windows)} janela(s) aberta(s): {listing}."
                return True, summary, "window_list", {}
            case SwitchDesktopAction(n=n):
                res = await sc.switch_desktop(n)
                return res.success, res.summary, str(n), {"n": n}


def _audit_fallback(spec: ActionSpec) -> tuple[str, dict[str, Any]]:
    """Coleta target/params quando _run_action levantou exceção antes de retornar."""
    match spec:
        case OpenAppAction(name=name) | CloseAppAction(name=name):
            return name, {"name": name}
        case OpenUrlAction(url=url):
            return url, {"url": url}
        case FocusWindowAction(query=query):
            target = query.title_contains or query.app_name or "unknown"
            return (
                target,
                {"title_contains": query.title_contains, "app_name": query.app_name},
            )
        case ListWindowsAction():
            return "window_list", {}
        case SwitchDesktopAction(n=n):
            return str(n), {"n": n}


async def _set_status(
    on_status_change: Callable[[str], Awaitable[None]] | None,
    status: str,
) -> None:
    if on_status_change is not None:
        await on_status_change(status)


def _now_ms() -> int:
    return int(time.time() * 1000)


# Mapeamentos PT-BR pra não depender de locale do sistema (que pode não estar
# instalado no Fedora minimal ou estar em outro idioma).
_WEEKDAYS_PT = (
    "Segunda-feira", "Terça-feira", "Quarta-feira",
    "Quinta-feira", "Sexta-feira", "Sábado", "Domingo",
)
_MONTHS_PT = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)


def _build_runtime_context() -> dict[str, str]:
    """Monta o bloco vivo de contexto que vai pro system prompt do Gemini.

    Inclui horário formatado em PT-BR, OS e servidor de display. Capturado
    em cada turno cognitivo — barato (zero IO) e fresco.
    """
    now = datetime.now()
    when = (
        f"{_WEEKDAYS_PT[now.weekday()]}, "
        f"{now.day} de {_MONTHS_PT[now.month - 1]} de {now.year}, "
        f"{now.strftime('%H:%M')}"
    )
    display = os.environ.get("XDG_SESSION_TYPE") or "desconhecido"
    return {
        "Horário Local": when,
        "Sistema Operacional": "Fedora KDE Plasma",
        "Servidor de Display": display,
    }
