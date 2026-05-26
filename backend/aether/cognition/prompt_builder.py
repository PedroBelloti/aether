"""Constrói o payload `contents` no formato Gemini (lista de Content com role+parts).

O turno atual entra como último user message — não vem em `history` (history é o que
já foi salvo na Session antes deste turno).
"""

from __future__ import annotations

from google.genai import types

from aether.shared.types import Turn


def build_contents(current_user_text: str, history: list[Turn]) -> list[types.Content]:
    """Monta a lista de turnos pra `generate_content`."""
    contents: list[types.Content] = [
        types.Content(role=turn.role, parts=[types.Part.from_text(text=turn.content)])
        for turn in history
    ]
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=current_user_text)])
    )
    return contents
