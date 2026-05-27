"""Modelos pydantic da Memory (Fact, Episode).

Mantidos fora de `base.py` para alinhar com ARCHITECTURE §10 (estrutura de pastas).
"""

from __future__ import annotations

from pydantic import BaseModel


class Fact(BaseModel):
    """Informação estável sobre o usuário, organizada por categoria. Slice 4."""

    key: str
    value: str
    category: str
    created_at: int
    updated_at: int


class Episode(BaseModel):
    """Turno completo de conversa (input + resposta + metadados). Append-only.

    `snippet` é preenchido por `search_episodes` (FTS5 com markers ANSI) e fica
    `None` em leituras normais (`get_recent_episodes`). Não é persistido — é
    rendering derivado da query.
    """

    id: str
    session_id: str
    timestamp: int
    cognitive_engine: str  # 'gemini' (forward-compat pra futuros motores)
    input_modality: str  # 'text' | 'voice'
    user_input: str
    aether_response: str
    intent_type: str | None = None
    tokens_used: int | None = None
    latency_ms: int | None = None
    snippet: str | None = None
