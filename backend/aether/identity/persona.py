"""Implementação concreta de IIdentity: carrega prompts markdown e monta system_prompt."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from aether.identity.register_detector import detect_register
from aether.identity.responses import format_action_confirmation, format_error
from aether.memory.models import Fact
from aether.shared.errors import ConfigError
from aether.shared.types import Register

_PROMPTS_DIR = Path(__file__).parent / "prompts"


class Persona:
    """Carrega os fragmentos markdown da persona uma vez e monta system_prompt por registro."""

    def __init__(self) -> None:
        self._system_base = _read_prompt("system_base.md")
        self._register_technical = _read_prompt("register_technical.md")
        self._register_casual = _read_prompt("register_casual.md")
        self._channel_addendum = _read_prompt("gemini_text_addendum.md")

    def detect_register(self, text: str) -> Register:
        return detect_register(text)

    def build_system_prompt(
        self, register: Register, facts: list[Fact] | None = None
    ) -> str:
        """Concatena base + fragmento de registro + addendum + bloco de facts.

        `facts` vem do `memory.get_facts()` quando o Orchestrator escala pra
        Cognition. Quando vazio/None o bloco fica omitido — sessão sem memória
        produz exatamente o prompt pré-Slice 4 (backwards compatible).
        """
        sections = [
            self._system_base,
            self._register_technical if register == "technical" else self._register_casual,
            self._channel_addendum,
        ]
        facts_block = _format_facts_block(facts) if facts else ""
        if facts_block:
            sections.append(facts_block)
        return "\n\n".join(sections)

    def format_action_confirmation(self, summary: str, register: Register) -> str:
        return format_action_confirmation(summary, register)

    def format_error(self, message: str, register: Register) -> str:
        return format_error(message, register)


def _format_facts_block(facts: list[Fact]) -> str:
    """Agrupa facts por categoria e renderiza em markdown enxuto pro prompt."""
    by_category: dict[str, list[Fact]] = defaultdict(list)
    for f in facts:
        by_category[f.category].append(f)

    lines = ["## O que você sabe sobre Belloti"]
    for category in sorted(by_category):
        lines.append("")
        lines.append(f"### {category}")
        for fact in sorted(by_category[category], key=lambda x: x.key):
            lines.append(f"- {fact.key}: {fact.value}")
    return "\n".join(lines)


def _read_prompt(name: str) -> str:
    path = _PROMPTS_DIR / name
    if not path.is_file():
        raise ConfigError(f"Prompt não encontrado: {path}", code="aether.config.prompt_missing")
    return path.read_text(encoding="utf-8").strip()
