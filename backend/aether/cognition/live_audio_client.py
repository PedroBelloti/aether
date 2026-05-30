"""LiveAudioClient: implementação Gemini Live de `ILiveAudioEngine` (Fase 1).

WS bidirecional persistente. Para cada `open_session`, dispara um `asyncio.Task`
em background que segura o `async with client.aio.live.connect(...)` aberto e
empurra eventos do `session.receive()` numa `asyncio.Queue` que o consumidor
itera via `events()`.

Idle timeout: cada `send_*` e cada evento recebido toca `last_activity`. Uma
task watcher polla e dispara `aclose()` quando o gap excede o configurado.

Tool calling: passamos os callables Python no `tools=`. Configuramos
`automatic_function_calling=disable=True` para que o servidor *emita*
`tool_call` no stream em vez de tentar executar localmente — assim o
Orchestrator mantém auditoria/metric e reusa o mesmo executor do canal texto.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import types

from aether.cognition.live_base import (
    ILiveAudioEngine,
    LiveAudioOut,
    LiveEvent,
    LiveSession,
    LiveToolCall,
    LiveTranscriptDelta,
    LiveTurnComplete,
)
from aether.shared.errors import AetherError
from aether.telemetry import get_logger

logger = get_logger(__name__)

# Tempo máximo aguardando handshake antes de desistir e fechar.
_CONNECT_TIMEOUT_SECONDS = 10.0


class LiveAudioClientError(AetherError):
    """Falha no canal Live."""

    code = "aether.cognition.live_error"


class _GeminiLiveSession:
    """Implementação concreta de `LiveSession` para Gemini Live.

    O `async with client.aio.live.connect(...)` precisa ficar aberto fora deste
    método — daí o padrão de runner em task separada com `Event` de sincronia.
    """

    def __init__(
        self,
        *,
        client: genai.Client,
        model: str,
        session_id: str,
        system_prompt: str,
        available_tools: list[Any],
        idle_timeout_seconds: float,
        input_sample_rate: int,
    ) -> None:
        self.session_id = session_id
        self._client = client
        self._model = model
        self._system_prompt = system_prompt
        self._tools = available_tools
        self._idle_timeout = idle_timeout_seconds
        self._input_sample_rate = input_sample_rate

        self._gemini_session: Any = None
        self._ready = asyncio.Event()
        self._closed = asyncio.Event()
        self._connect_error: BaseException | None = None
        self._event_queue: asyncio.Queue[LiveEvent | None] = asyncio.Queue()
        self._last_activity = time.monotonic()
        self._runner_task: asyncio.Task[None] | None = None
        self._idle_task: asyncio.Task[None] | None = None
        self._close_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Dispara o runner e aguarda handshake. Sobe `LiveAudioClientError` em falha."""
        self._runner_task = asyncio.create_task(
            self._runner(), name=f"live-session-{self.session_id}"
        )
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=_CONNECT_TIMEOUT_SECONDS)
        except TimeoutError as exc:
            await self.aclose()
            raise LiveAudioClientError(
                f"Gemini Live não conectou em {_CONNECT_TIMEOUT_SECONDS}s"
            ) from exc
        if self._connect_error is not None:
            await self.aclose()
            raise LiveAudioClientError(
                f"Falha ao conectar Gemini Live: {self._connect_error}"
            ) from self._connect_error

    def _build_config(self) -> types.LiveConnectConfig:
        config_kwargs: dict[str, Any] = {
            "response_modalities": ["AUDIO"],
            "system_instruction": types.Content(
                parts=[types.Part(text=self._system_prompt)]
            ),
            # Pedimos transcript dos dois lados — input pra registrar o que o
            # usuário falou, output pra persistir em `episode.aether_response`.
            "input_audio_transcription": types.AudioTranscriptionConfig(),
            "output_audio_transcription": types.AudioTranscriptionConfig(),
        }
        if self._tools:
            config_kwargs["tools"] = self._tools
        return types.LiveConnectConfig(**config_kwargs)

    async def _runner(self) -> None:
        """Mantém a sessão Live aberta. Roda até `aclose` ou erro."""
        config = self._build_config()
        try:
            async with self._client.aio.live.connect(
                model=self._model, config=config
            ) as gemini:
                self._gemini_session = gemini
                self._ready.set()
                self._idle_task = asyncio.create_task(
                    self._idle_watcher(), name=f"live-idle-{self.session_id}"
                )
                logger.info(
                    "live_session_connected",
                    session_id=self.session_id,
                    model=self._model,
                )
                try:
                    # receive() esgota o gerador ao fim de cada turno
                    # (turn_complete). Pra conversa contínua, reabrimos receive()
                    # a cada turno mantendo a MESMA conexão (o `async with` não
                    # fecha). Sem esse laço externo a sessão morreria após a
                    # primeira resposta e os chunks seguintes falhariam.
                    while not self._closed.is_set():
                        async for response in gemini.receive():
                            await self._handle_response(response)
                            if self._closed.is_set():
                                break
                except asyncio.CancelledError:
                    raise
        except asyncio.CancelledError:
            # Cancelamento controlado via aclose() — sai limpo.
            pass
        except Exception as exc:
            # Falha de rede / handshake / SDK. Captura pro start() reportar.
            self._connect_error = exc
            if not self._ready.is_set():
                self._ready.set()  # libera quem espera handshake
            logger.error(
                "live_session_runner_failed",
                session_id=self.session_id,
                error=str(exc),
            )
        finally:
            if self._idle_task is not None and not self._idle_task.done():
                self._idle_task.cancel()
            await self._event_queue.put(None)
            self._closed.set()
            self._gemini_session = None
            logger.info("live_session_closed", session_id=self.session_id)

    async def _handle_response(self, response: Any) -> None:
        """Traduz `LiveServerMessage` do SDK em `LiveEvent`s nossos."""
        # Áudio inline (caminho mais quente do stream).
        data = getattr(response, "data", None)
        if data:
            self._touch()
            await self._event_queue.put(LiveAudioOut(data=data))

        sc = getattr(response, "server_content", None)
        if sc is not None:
            in_tx = getattr(sc, "input_transcription", None)
            if in_tx and getattr(in_tx, "text", None):
                self._touch()
                await self._event_queue.put(
                    LiveTranscriptDelta(text=in_tx.text, source="input")
                )
            out_tx = getattr(sc, "output_transcription", None)
            if out_tx and getattr(out_tx, "text", None):
                self._touch()
                await self._event_queue.put(
                    LiveTranscriptDelta(text=out_tx.text, source="output")
                )
            if getattr(sc, "turn_complete", False):
                await self._event_queue.put(LiveTurnComplete())

        tc = getattr(response, "tool_call", None)
        if tc is not None:
            for fc in getattr(tc, "function_calls", None) or []:
                self._touch()
                await self._event_queue.put(
                    LiveToolCall(
                        id=getattr(fc, "id", None) or fc.name,
                        name=fc.name,
                        args=dict(getattr(fc, "args", None) or {}),
                    )
                )

    async def _idle_watcher(self) -> None:
        # Poll a cada 1/4 do timeout (mínimo 5s, máximo 30s) — barato e bom enough.
        poll_interval = max(5.0, min(self._idle_timeout / 4.0, 30.0))
        while not self._closed.is_set():
            try:
                await asyncio.sleep(poll_interval)
            except asyncio.CancelledError:
                return
            if time.monotonic() - self._last_activity > self._idle_timeout:
                logger.info(
                    "live_session_idle_timeout",
                    session_id=self.session_id,
                    idle_seconds=self._idle_timeout,
                )
                # Dispara aclose em fire-and-forget pra não bloquear o watcher.
                # Guardamos referência pra evitar GC silencioso do task.
                self._close_task = asyncio.create_task(
                    self.aclose(), name=f"live-close-{self.session_id}"
                )
                return

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    async def send_audio_chunk(self, data: bytes) -> None:
        if self._gemini_session is None:
            raise LiveAudioClientError("Sessão Live não está conectada.")
        self._touch()
        mime = f"audio/pcm;rate={self._input_sample_rate}"
        await self._gemini_session.send_realtime_input(
            audio=types.Blob(data=data, mime_type=mime)
        )

    async def send_tool_response(
        self, call_id: str, name: str, response: dict[str, Any]
    ) -> None:
        if self._gemini_session is None:
            raise LiveAudioClientError("Sessão Live não está conectada.")
        self._touch()
        await self._gemini_session.send_tool_response(
            function_responses=[
                types.FunctionResponse(id=call_id, name=name, response=response)
            ]
        )

    async def send_interrupt(self) -> None:
        # Refino do barge-in fica pro Sub-slice 1.4 — o SDK Live trata
        # interrupção implícita quando novo input chega durante a fala. Aqui só
        # logamos pra rastrear a intenção do Orchestrator.
        logger.debug("live_session_interrupt_requested", session_id=self.session_id)

    async def aclose(self) -> None:
        if self._closed.is_set() and (
            self._runner_task is None or self._runner_task.done()
        ):
            return
        self._closed.set()
        if self._runner_task is not None and not self._runner_task.done():
            self._runner_task.cancel()
            try:
                await self._runner_task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.debug(
                    "live_session_runner_exit_error",
                    session_id=self.session_id,
                    error=str(exc),
                )
        # Drena a queue pra liberar quem está iterando.
        await self._event_queue.put(None)

    async def events(self) -> AsyncIterator[LiveEvent]:
        while True:
            ev = await self._event_queue.get()
            if ev is None:
                return
            yield ev


class LiveAudioClient(ILiveAudioEngine):
    """Provedor de sessões Gemini Live."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        idle_timeout_seconds: float = 300.0,
        input_sample_rate: int = 16_000,
    ) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._idle_timeout = idle_timeout_seconds
        self._input_sample_rate = input_sample_rate

    async def open_session(
        self,
        *,
        session_id: str,
        system_prompt: str,
        available_tools: list[Any],
    ) -> LiveSession:
        session = _GeminiLiveSession(
            client=self._client,
            model=self._model,
            session_id=session_id,
            system_prompt=system_prompt,
            available_tools=available_tools,
            idle_timeout_seconds=self._idle_timeout,
            input_sample_rate=self._input_sample_rate,
        )
        await session.start()
        return session
