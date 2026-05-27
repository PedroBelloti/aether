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


def format_network_offline(register: Register) -> str:
    """Mensagem quando o Gemini estourou timeout — provavelmente rede caiu.

    Sai sem chamar LLM de novo; orienta Belloti pros atalhos N2 + comandos
    locais que continuam funcionando offline.
    """
    if register == "casual":
        return (
            "Belloti, sua conexão parece estar caindo — o Gemini não respondeu a tempo. "
            "Enquanto isso, atalhos locais ainda rolam: 'abre firefox', 'vai pra desktop 2', "
            ":facts, :metrics, :audit recent."
        )
    return (
        "Gemini não respondeu dentro do timeout configurado (provável queda de conexão). "
        "Atalhos do Intent Router N2 e comandos :facts, :recall, :metrics, :audit recent "
        "continuam disponíveis localmente."
    )
