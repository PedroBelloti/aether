"""Estado volátil da conversa: histórico de Turns por session_id.

Slice 1: tudo em memória. Persistência é responsabilidade da Memory (SQLite, episodes).
Quando o backend reinicia, Sessions começam zeradas — o passado vive na Memory.

Fase 1: a `Session` também guarda o handle da `LiveSession` (canal voz, lazy) e
o `active_turn_task` — quando um novo input chega (qualquer canal) durante um
turno em andamento, o turno anterior é cancelado pra dar prioridade ao mais
recente (decisão arquitetural Sub-slice 1.1).
"""

from __future__ import annotations

import asyncio
from typing import Any

from aether.cognition.live_base import LiveSession
from aether.shared.types import Turn, TurnRole


class Session:
    """History volátil de Turns de uma única conversa."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._history: list[Turn] = []
        self._voice_handle: LiveSession | None = None
        self._active_turn_task: asyncio.Task[Any] | None = None

    def add_turn(self, role: TurnRole, content: str) -> None:
        self._history.append(Turn(role=role, content=content))

    def get_history(self) -> list[Turn]:
        # Cópia defensiva — quem chama não muta o estado interno.
        return list(self._history)

    # ---- Canal de voz (Fase 1) ----

    @property
    def has_voice(self) -> bool:
        return self._voice_handle is not None

    @property
    def voice(self) -> LiveSession | None:
        return self._voice_handle

    def attach_voice(self, handle: LiveSession) -> None:
        self._voice_handle = handle

    def detach_voice(self) -> None:
        self._voice_handle = None

    # ---- Cancelamento de turno (Fase 1) ----

    def set_active_turn(self, task: asyncio.Task[Any]) -> None:
        self._active_turn_task = task

    def clear_active_turn(self) -> None:
        self._active_turn_task = None

    def cancel_active_turn(self) -> bool:
        """Cancela o turno em execução, se houver. Retorna True se cancelou algo.

        Não aguarda o cancelamento concluir — quem chamar deve dar `await` no
        task próprio se precisar serializar. Aqui só sinaliza.
        """
        task = self._active_turn_task
        if task is None or task.done():
            return False
        task.cancel()
        return True


class SessionManager:
    """Mantém dict[session_id -> Session]. Cria sob demanda."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get_or_create(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            self._sessions[session_id] = Session(session_id)
        return self._sessions[session_id]

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)
