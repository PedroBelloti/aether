"""Orchestrator: coordena identity + cognition + memory + intent_router por turno.

Slice 3: o IntentRouter Nível 2 roda antes da Cognition. Quando a melhor regra
passa do threshold (0.85), o Orchestrator chama o SystemControl direto — zero
tokens, latência baixa, intent_type cravado no episode. Quando escala, segue o
fluxo Gemini com tool calling do Slice 2 sem nenhuma alteração.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from aether.cognition.base import CognitionInput, ICognitiveEngine
from aether.cognition.live_base import (
    ILiveAudioEngine,
    LiveAudioOut,
    LiveSession,
    LiveToolCall,
    LiveTranscriptDelta,
    LiveTurnComplete,
)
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
from aether.shared.types import (
    AetherResponse,
    AudioResponseEnd,
    AudioStart,
    GestureDetected,
    Register,
)
from aether.system_control import ISystemControl
from aether.telemetry import MetricsLogger, get_logger
from aether.telemetry.audit import AuditLogger
from aether.web_agent.base import IWebAgent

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
        live_cognition: ILiveAudioEngine | None = None,
        web_agent: IWebAgent | None = None,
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
        # Web Agent (Fase 3): None quando run_web_agent=False. Exposto só no canal
        # texto por ora (voz não recebe as web tools — ver _list_tools).
        self._web_agent = web_agent
        # `live_cognition` é None enquanto Belloti não tiver `GOOGLE_API_KEY` ou
        # se o canal de voz estiver desativado por config — os handlers
        # `handle_audio_*` levantam erro amigável nesse caso.
        self._live_cognition = live_cognition
        self._voice_contexts: dict[str, _VoiceContext] = {}

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
        on_confirm: Callable[[str], Awaitable[bool]] | None = None,
    ) -> AetherResponse:
        started_at_ms = _now_ms()
        session = self._sessions.get_or_create(session_id)
        # Decisão arquitetural Fase 1: novo input cancela turno em andamento.
        # Se a Aether estava falando por voz, manda interrupt no WS Live.
        await self._cancel_prior_turn(session)
        current = asyncio.current_task()
        if current is not None:
            session.set_active_turn(current)
        register = self._identity.detect_register(text)

        try:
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
                on_confirm=on_confirm,
            )
        finally:
            session.clear_active_turn()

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
        on_confirm: Callable[[str], Awaitable[bool]] | None = None,
    ) -> AetherResponse:
        await self._metrics_logger.increment("intent.escalated")
        await self._metrics_logger.increment("intent.main_llm_calls")

        # Carrega os facts pra injetar no system prompt. Custo é uma SELECT
        # única no SQLite — poucos facts (<50 esperado em Fase 0).
        facts = await self._memory.get_facts()
        runtime_context = _build_runtime_context()
        system_prompt = self._identity.build_system_prompt(
            register,
            facts=facts,
            runtime_context=runtime_context,
            web_agent_enabled=self._web_agent is not None,
        )
        history_before = session.get_history()

        tools = AetherTools(
            system_control=self._system_control,
            audit_logger=self._audit_logger,
            memory=self._memory,
            on_status_change=on_status_change,
            cognitive_engine=self._engine_name,
            tomtom_api_key=self._tomtom_api_key,
            web_agent=self._web_agent,
            confirm=on_confirm,
        )
        # Canal texto enxerga as web tools (Fase 3) quando o agent está ligado.
        available_tools = _list_tools(tools, include_web=self._web_agent is not None)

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

    # ============================================================
    # Canal de voz (Fase 1 — Sub-slice 1.1)
    # ============================================================

    async def handle_audio_start(
        self,
        session_id: str,
        audio_start: AudioStart,
        on_response_chunk: Callable[[bytes], Awaitable[None]],
        on_response_end: Callable[[AudioResponseEnd], Awaitable[None]],
    ) -> None:
        if self._live_cognition is None:
            raise OrchestratorError(
                "Canal de voz indisponível: live_cognition não configurado."
            )

        # Cliente pode divergir do sample rate canônico — só logamos, não
        # rejeitamos. O CLI da Fase 1 sempre vai bater com Settings.
        if audio_start.sample_rate != 16_000 or audio_start.channels != 1:
            logger.warning(
                "audio_start_nonstandard_format",
                session_id=session_id,
                sample_rate=audio_start.sample_rate,
                channels=audio_start.channels,
            )

        session = self._sessions.get_or_create(session_id)
        # Novo PTT cancela qualquer turno em andamento (texto ou voz prévia).
        await self._cancel_prior_turn(session)

        ctx = self._voice_contexts.get(session_id)
        if ctx is None:
            # Lazy: primeira chegada de audio:start abre WS Live.
            ctx = await self._open_voice_context(
                session=session,
                session_id=session_id,
                on_response_chunk=on_response_chunk,
                on_response_end=on_response_end,
            )
            self._voice_contexts[session_id] = ctx
        else:
            # Reuso: WS já aberto. Atualiza callbacks (sid pode ter mudado entre
            # reconexões do Socket.IO) e inicia novo turno limpo.
            ctx.on_response_chunk = on_response_chunk
            ctx.on_response_end = on_response_end
            ctx.turn_state = _VoiceTurnState(started_at_ms=_now_ms())

        await self._metrics_logger.increment("voice.turns_started")

    async def handle_audio_chunk(self, session_id: str, data: bytes) -> None:
        ctx = self._voice_contexts.get(session_id)
        if ctx is None:
            logger.debug("audio_chunk_without_session", session_id=session_id)
            return
        try:
            await ctx.handle.send_audio_chunk(data)
        except Exception as exc:
            logger.warning(
                "audio_chunk_send_failed", session_id=session_id, error=str(exc)
            )

    async def handle_audio_interrupt(self, session_id: str) -> None:
        ctx = self._voice_contexts.get(session_id)
        if ctx is None:
            return
        await ctx.handle.send_interrupt()
        session = self._sessions.get(session_id)
        if session is not None:
            await self._cancel_prior_turn(session)
        await self._metrics_logger.increment("voice.interrupts")

    async def handle_audio_close(self, session_id: str) -> None:
        ctx = self._voice_contexts.pop(session_id, None)
        if ctx is None:
            return
        # Para o consumer antes de fechar o handle pra não vazar task pendente.
        consumer = ctx.consumer_task
        if consumer is not None and not consumer.done():
            consumer.cancel()
            try:
                await consumer
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.debug(
                    "voice_consumer_exit_error", session_id=session_id, error=str(exc)
                )
        await ctx.handle.aclose()
        session = self._sessions.get(session_id)
        if session is not None:
            session.detach_voice()
        logger.info("voice_context_closed", session_id=session_id)

    async def handle_gesture(self, session_id: str, gesture: GestureDetected) -> None:
        """N1 dos gestos (Fase 2): mapeia gesto → ação no SO/sessão.

        FIST = freio de mão (barge-in/cancela turno). PINCH = toggle de voz
        (ação plena no 2.3 — aqui só audita). PALM é tratado localmente no
        renderer (mostra/esconde overlay); se chegar aqui, só registramos.
        """
        name = gesture.gesture
        await self._metrics_logger.increment("gesture.detected", tags={"gesture": name})

        if name == "fist":
            # Corta a fala da Aether e cancela qualquer turno em andamento.
            session = self._sessions.get(session_id)
            if session is not None:
                await self._cancel_prior_turn(session)
            action_type = "gesture_stop"
        elif name == "pinch":
            action_type = "gesture_voice_toggle"  # ação plena no 2.3
        else:
            action_type = "gesture_overlay"  # PALM — local no renderer

        await self._audit_logger.record_audit(
            action_type=action_type,
            success=True,
            triggered_by="gesture",
            target=name,
        )
        logger.info("gesture_handled", session_id=session_id, gesture=name, action=action_type)

    async def _cancel_prior_turn(self, session: Session) -> None:
        """Cancela texto em andamento e/ou interrompe Aether falando."""
        if session.cancel_active_turn():
            logger.debug("active_turn_cancelled", session_id=session.session_id)
        if session.has_voice and session.voice is not None:
            try:
                await session.voice.send_interrupt()
            except Exception as exc:
                logger.debug(
                    "voice_interrupt_failed",
                    session_id=session.session_id,
                    error=str(exc),
                )

    async def _open_voice_context(
        self,
        *,
        session: Session,
        session_id: str,
        on_response_chunk: Callable[[bytes], Awaitable[None]],
        on_response_end: Callable[[AudioResponseEnd], Awaitable[None]],
    ) -> _VoiceContext:
        assert self._live_cognition is not None  # checado no handle_audio_start
        # Voz começa em registro casual por default — Belloti pode mudar depois;
        # detecção via transcript_in fica pro Sub-slice 1.4.
        register: Register = "casual"
        web_enabled = self._web_agent is not None
        facts = await self._memory.get_facts()
        runtime_context = _build_runtime_context()
        system_prompt = self._identity.build_system_prompt(
            register,
            facts=facts,
            runtime_context=runtime_context,
            web_agent_enabled=web_enabled,
            voice_confirm=web_enabled,
        )

        tools_instance = AetherTools(
            system_control=self._system_control,
            audit_logger=self._audit_logger,
            memory=self._memory,
            on_status_change=None,  # canal voz não usa status visual hoje
            cognitive_engine=self._engine_name,
            tomtom_api_key=self._tomtom_api_key,
            web_agent=self._web_agent,
            # Sem `confirm` (teclado) na voz: a confirmação de escrita é falada,
            # mediada pelo modelo via param `confirmed` (ver web_agent_voice_confirm).
        )
        tools_list = _list_tools(tools_instance, include_web=web_enabled)
        tools_by_name: dict[str, Callable[..., Awaitable[Any]]] = {
            fn.__name__: fn for fn in tools_list
        }

        live_session = await self._live_cognition.open_session(
            session_id=session_id,
            system_prompt=system_prompt,
            available_tools=tools_list,
        )
        session.attach_voice(live_session)

        ctx = _VoiceContext(
            handle=live_session,
            tools_by_name=tools_by_name,
            on_response_chunk=on_response_chunk,
            on_response_end=on_response_end,
            turn_state=_VoiceTurnState(started_at_ms=_now_ms()),
            consumer_task=None,  # set abaixo
        )
        ctx.consumer_task = asyncio.create_task(
            self._consume_voice_events(session_id, ctx),
            name=f"voice-consumer-{session_id}",
        )
        return ctx

    async def _consume_voice_events(
        self, session_id: str, ctx: _VoiceContext
    ) -> None:
        """Loop principal de eventos do stream Gemini Live.

        Mapeia cada `LiveEvent` pro callback/ação correta. Persiste o `Episode`
        no `LiveTurnComplete`. Termina quando o handle fecha (idle ou close).
        """
        try:
            async for event in ctx.handle.events():
                if isinstance(event, LiveAudioOut):
                    try:
                        await ctx.on_response_chunk(event.data)
                    except Exception as exc:
                        logger.warning(
                            "voice_chunk_emit_failed",
                            session_id=session_id,
                            error=str(exc),
                        )
                elif isinstance(event, LiveTranscriptDelta):
                    if event.source == "input":
                        ctx.turn_state.transcript_in.append(event.text)
                    else:
                        ctx.turn_state.transcript_out.append(event.text)
                elif isinstance(event, LiveToolCall):
                    await self._handle_voice_tool_call(session_id, ctx, event)
                elif isinstance(event, LiveTurnComplete):
                    await self._finalize_voice_turn(session_id, ctx)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error(
                "voice_consumer_failed", session_id=session_id, error=str(exc)
            )

    async def _handle_voice_tool_call(
        self, session_id: str, ctx: _VoiceContext, call: LiveToolCall
    ) -> None:
        fn = ctx.tools_by_name.get(call.name)
        if fn is None:
            logger.warning(
                "voice_tool_unknown",
                session_id=session_id,
                name=call.name,
            )
            await ctx.handle.send_tool_response(
                call.id, call.name, {"error": "tool desconhecida"}
            )
            return

        started_ms = _now_ms()
        try:
            result = await fn(**call.args)
        except Exception as exc:
            logger.warning(
                "voice_tool_failed",
                session_id=session_id,
                name=call.name,
                error=str(exc),
            )
            await ctx.handle.send_tool_response(
                call.id, call.name, {"error": str(exc)}
            )
            return
        finally:
            duration_ms = _now_ms() - started_ms
            await self._metrics_logger.timing(
                "voice.tool_latency",
                value_ms=float(duration_ms),
                tags={"tool": call.name},
            )

        ctx.turn_state.tools_executed += 1
        # AetherTools devolve dict serializável — passa direto pro Live.
        payload = result if isinstance(result, dict) else {"result": result}
        await ctx.handle.send_tool_response(call.id, call.name, payload)

    async def _finalize_voice_turn(
        self, session_id: str, ctx: _VoiceContext
    ) -> None:
        transcript_in = "".join(ctx.turn_state.transcript_in).strip()
        transcript_out = "".join(ctx.turn_state.transcript_out).strip()
        latency_ms = _now_ms() - ctx.turn_state.started_at_ms

        # Avisa o frontend antes de tocar o banco — UX não espera persistência.
        try:
            await ctx.on_response_end(
                AudioResponseEnd(
                    transcript_in=transcript_in or None,
                    transcript_out=transcript_out or None,
                    latency_ms=latency_ms,
                )
            )
        except Exception as exc:
            logger.warning(
                "voice_response_end_emit_failed",
                session_id=session_id,
                error=str(exc),
            )

        # Só persiste se houve conteúdo — turnos vazios (e.g. ruído) não viram episode.
        if transcript_in or transcript_out:
            session = self._sessions.get_or_create(session_id)
            session.add_turn("user", transcript_in or "[áudio sem transcript]")
            session.add_turn("model", transcript_out or "[sem resposta textual]")
            episode = Episode(
                id=str(uuid.uuid4()),
                session_id=session_id,
                timestamp=_now_ms(),
                cognitive_engine=self._engine_name,
                input_modality="voice",
                user_input=transcript_in or "[áudio sem transcript]",
                aether_response=transcript_out or "[sem resposta textual]",
                tokens_used=None,  # Live não reporta tokens hoje
                latency_ms=latency_ms,
            )
            await self._memory.record_episode(episode)

        await self._metrics_logger.timing(
            "voice.turn_latency", value_ms=float(latency_ms)
        )
        logger.info(
            "voice_turn_handled",
            session_id=session_id,
            latency_ms=latency_ms,
            tools_executed=ctx.turn_state.tools_executed,
            transcript_in_chars=len(transcript_in),
            transcript_out_chars=len(transcript_out),
        )
        # Reset do turn state pra acumulação do próximo turno.
        ctx.turn_state = _VoiceTurnState(started_at_ms=_now_ms())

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


def _list_tools(
    tools: AetherTools, *, include_web: bool = False
) -> list[Callable[..., Awaitable[Any]]]:
    """Lista de tools expostas pro motor cognitivo.

    O núcleo (SO + memória + ambient) é igual nos dois canais. As web tools
    (Fase 3) só entram quando `include_web` — hoje só o canal texto, e só quando
    o web agent está habilitado (run_web_agent).
    """
    core: list[Callable[..., Awaitable[Any]]] = [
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
    if include_web:
        core += [
            tools.web_navigate,
            tools.web_extract,
            tools.web_fill,
            tools.web_click,
        ]
    return core


# ============================================================
# Estado interno do canal de voz (Sub-slice 1.1)
# ============================================================


@dataclass
class _VoiceTurnState:
    """Acumula transcripts + métricas do turno em andamento.

    Resetado a cada `LiveTurnComplete` e a cada novo `audio:start` (PTT novo).
    """

    started_at_ms: int
    transcript_in: list[str] = field(default_factory=list)
    transcript_out: list[str] = field(default_factory=list)
    tools_executed: int = 0


@dataclass
class _VoiceContext:
    """Recursos vivos de uma sessão de voz (WS + consumer task + callbacks)."""

    handle: LiveSession
    tools_by_name: dict[str, Callable[..., Awaitable[Any]]]
    on_response_chunk: Callable[[bytes], Awaitable[None]]
    on_response_end: Callable[[AudioResponseEnd], Awaitable[None]]
    turn_state: _VoiceTurnState
    consumer_task: asyncio.Task[None] | None
