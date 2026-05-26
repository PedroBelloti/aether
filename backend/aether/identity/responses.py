"""Templates de resposta sem LLM (confirmações de ação, erros).

Slice 1 só estrutura. Usado mais a partir do Slice 2, quando System Control entra.
"""

from __future__ import annotations

from aether.shared.types import Register


def format_action_confirmation(summary: str, register: Register) -> str:
    """Confirmação curta de uma ação executada."""
    if register == "casual":
        return f"Pronto. {summary}"
    return summary


def format_error(message: str, register: Register) -> str:
    """Erro pra mostrar ao usuário (não vai pro LLM)."""
    if register == "casual":
        return f"Deu ruim: {message}"
    return f"Erro: {message}"
