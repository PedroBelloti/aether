"""Heurística simples pra detectar registro tonal (technical / casual).

Sem LLM. Slice 1: keywords explícitas + tamanho do input. Default técnico em desempate.
"""

from __future__ import annotations

from aether.shared.types import Register

# Palavras curtas indicativas de comando rápido ou conversa leve.
_CASUAL_KEYWORDS: frozenset[str] = frozenset(
    {
        "abre",
        "fecha",
        "abrir",
        "fechar",
        "inicia",
        "vai",
        "volta",
        "minimiza",
        "maximiza",
        "oi",
        "olá",
        "ola",
        "fala",
        "e ai",
        "e aí",
        "valeu",
        "vlw",
        "tmj",
        "blz",
        "beleza",
    }
)

# Palavras indicativas de discussão técnica.
_TECHNICAL_KEYWORDS: frozenset[str] = frozenset(
    {
        "explica",
        "explique",
        "como",
        "por que",
        "porque",
        "arquitetura",
        "código",
        "codigo",
        "implementa",
        "refator",
        "design",
        "padrão",
        "padrao",
        "rest",
        "api",
        "http",
        "websocket",
        "async",
        "função",
        "funcao",
        "classe",
        "tipo",
        "tipos",
    }
)

_CASUAL_MAX_WORDS = 6


def detect_register(text: str) -> Register:
    """Retorna 'casual' se o input parece comando curto/conversa leve, senão 'technical'."""
    normalized = text.lower().strip()
    casual_score = _count_hits(normalized, _CASUAL_KEYWORDS)
    technical_score = _count_hits(normalized, _TECHNICAL_KEYWORDS)
    is_short = len(normalized.split()) <= _CASUAL_MAX_WORDS

    if casual_score > technical_score and is_short:
        return "casual"
    return "technical"


def _count_hits(text: str, keywords: frozenset[str]) -> int:
    return sum(1 for kw in keywords if kw in text)
