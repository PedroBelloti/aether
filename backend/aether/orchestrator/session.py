"""Estado volátil da conversa: histórico de Turns por session_id.

Slice 1: tudo em memória. Persistência é responsabilidade da Memory (SQLite, episodes).
Quando o backend reinicia, Sessions começam zeradas — o passado vive na Memory.
"""

from __future__ import annotations

from aether.shared.types import Turn, TurnRole


class Session:
    """History volátil de Turns de uma única conversa."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._history: list[Turn] = []

    def add_turn(self, role: TurnRole, content: str) -> None:
        self._history.append(Turn(role=role, content=content))

    def get_history(self) -> list[Turn]:
        # Cópia defensiva — quem chama não muta o estado interno.
        return list(self._history)


class SessionManager:
    """Mantém dict[session_id -> Session]. Cria sob demanda."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get_or_create(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            self._sessions[session_id] = Session(session_id)
        return self._sessions[session_id]
